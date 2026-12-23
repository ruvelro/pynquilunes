import socket
import threading
from types import SimpleNamespace

import pytest

from quinquis import ai_bridge
from quinquis.ai_bridge import CpuBridge, cpu_view
from quinquis.engine import GameEngine
from quinquis.models import Card


def _engine_cpu_leads() -> GameEngine:
    engine = GameEngine()
    engine.new_match(mode="ia", player_starts=False)
    st = engine.state
    st.cpu_hand = [Card("As", "Oros"), Card("Rey", "Espadas"), Card("3", "Copas")]
    st.player_hand = [Card("5", "Bastos")]
    return engine


def _engine_cpu_responds() -> GameEngine:
    engine = GameEngine()
    engine.new_match(mode="ia", player_starts=True)
    st = engine.state
    st.cpu_hand = [Card("As", "Oros"), Card("Rey", "Espadas"), Card("2", "Espadas")]
    st.player_hand = [Card("7", "Espadas"), Card("5", "Bastos")]
    engine.lead_by_player(0)  # 7-Espadas
    return engine


# --------------------------------------------------------------------- motor
def test_cpu_legal_moves_when_leading_and_responding() -> None:
    assert _engine_cpu_leads().cpu_legal_moves() == [0, 1, 2]
    assert _engine_cpu_responds().cpu_legal_moves() == [1, 2]


def test_lead_by_cpu_with_external_index() -> None:
    engine = _engine_cpu_leads()
    card = engine.lead_by_cpu(2)
    assert card == Card("3", "Copas")
    assert engine.state.table_cpu == Card("3", "Copas")
    assert Card("3", "Copas") not in engine.state.cpu_hand


def test_respond_by_cpu_with_external_index_validates_suit() -> None:
    engine = _engine_cpu_responds()
    with pytest.raises(ValueError):
        engine.respond_by_cpu(0)  # As-Oros no es Espadas
    _, card, responded = engine.respond_by_cpu(2)
    assert responded and card == Card("2", "Espadas")


def test_cpu_view_hides_player_cards() -> None:
    view = cpu_view(_engine_cpu_responds())
    assert view["cartas_jugador"] == 1
    assert view["mesa"]["carta_jugador"] == "7-Espadas"
    assert "5-Bastos" not in str(view)


# --------------------------------------------------------------------- puente
def test_bridge_request_submit_poll_cycle() -> None:
    engine = _engine_cpu_responds()
    bridge = CpuBridge()
    bridge.request("responder", cpu_view(engine))

    snap = bridge.wait_turn(timeout=0.1)
    assert snap["tu_turno"] is True and snap["accion"] == "responder"

    with pytest.raises(ValueError, match="ilegal"):
        bridge.submit("0")
    with pytest.raises(ValueError, match="No tienes"):
        bridge.submit("Sota-Copas")

    assert bridge.submit("rey de espadas")["jugada"] == "Rey-Espadas"
    with pytest.raises(ValueError, match="No es tu turno"):
        bridge.submit("1")
    assert bridge.poll_choice() == 1
    assert bridge.poll_choice() is None


def test_bridge_wait_choice_unblocks_from_other_thread() -> None:
    engine = _engine_cpu_leads()
    bridge = CpuBridge()
    bridge.request("salir", cpu_view(engine))
    threading.Timer(0.05, lambda: bridge.submit("1")).start()
    assert bridge.wait_choice(timeout=2) == 1


def test_bridge_new_match_cancels_pending_request() -> None:
    bridge = CpuBridge()
    bridge.request("salir", cpu_view(_engine_cpu_leads()))
    bridge.new_match()
    assert bridge.waiting_for_ai is False
    assert bridge.wait_turn(timeout=0.05)["tu_turno"] is False


def test_bridge_gives_up_sooner_when_no_ai_is_connected(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(ai_bridge.time, "monotonic", lambda: now[0])
    bridge = CpuBridge()
    assert bridge.seconds_until_fallback() is None  # no se ha pedido nada

    bridge.request("salir", cpu_view(_engine_cpu_leads()))
    assert bridge.ai_connected is False
    assert bridge.seconds_until_fallback() == ai_bridge.NO_AI_TIMEOUT

    now[0] += ai_bridge.NO_AI_TIMEOUT - 1
    bridge.snapshot()  # la IA da señales: se le deja más tiempo para pensar
    assert bridge.ai_connected is True
    assert bridge.seconds_until_fallback() == ai_bridge.THINKING_TIMEOUT - ai_bridge.NO_AI_TIMEOUT + 1

    now[0] += ai_bridge.THINKING_TIMEOUT
    assert bridge.seconds_until_fallback() == 0


def test_bridge_cancel_request_rejects_a_late_move() -> None:
    bridge = CpuBridge()
    bridge.request("salir", cpu_view(_engine_cpu_leads()))
    bridge.cancel_request()
    assert bridge.waiting_for_ai is False
    assert bridge.seconds_until_fallback() is None
    with pytest.raises(ValueError, match="No es tu turno"):
        bridge.submit("1")


def test_console_plays_alone_when_the_ai_does_not_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    from quinquis.console_ui import ConsoleGame

    monkeypatch.setattr(ai_bridge, "NO_AI_TIMEOUT", 0.0)
    game = ConsoleGame()
    game.engine = _engine_cpu_leads()
    game.bridge = CpuBridge()
    game.mcp_server = SimpleNamespace(url="http://127.0.0.1:0/mcp")  # type: ignore[assignment]

    assert game._ai_choice("salir") is None
    assert game.bridge.waiting_for_ai is False
    assert str(game.engine.lead_by_cpu(None)) == "As-Oros"  # juega como Normal: la más fuerte


def test_bridge_reports_result_even_if_new_match_started() -> None:
    engine = _engine_cpu_leads()
    engine.state.match_result = "Jugador"
    bridge = CpuBridge()
    bridge.publish(cpu_view(engine))  # fin de partida
    bridge.new_match()  # el humano empieza otra antes de que la IA pregunte
    bridge.request("salir", cpu_view(_engine_cpu_leads()))

    first = bridge.wait_turn(timeout=0.1)
    assert first["resultado"] == "Gana el jugador humano." and first["tu_turno"] is False
    second = bridge.wait_turn(timeout=0.1)
    assert second["tu_turno"] is True and second["resultado"] is None


# ------------------------------------------------------- servidor MCP (HTTP)
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_mcp_server_end_to_end() -> None:
    pytest.importorskip("mcp.server.mcpserver")
    import anyio
    from mcp import Client

    from quinquis.mcp_server import start_ai_control

    engine = _engine_cpu_leads()
    bridge, server = start_ai_control(_free_port())
    try:
        bridge.request("salir", cpu_view(engine))

        async def play() -> tuple[set[str], dict, dict]:
            async with Client(server.url) as client:
                tools = {t.name for t in (await client.list_tools()).tools}
                turn = await client.call_tool("esperar_turno", {"timeout_segundos": 5})
                played = await client.call_tool("jugar_carta", {"carta": "Rey-Espadas"})
                return tools, turn.structured_content, played.structured_content

        tools, turn, played = anyio.run(play)
        assert {"estado", "esperar_turno", "jugar_carta", "reglas"} <= tools
        assert turn["tu_turno"] is True and turn["accion"] == "salir"
        assert played["jugada"] == "Rey-Espadas"

        index = bridge.poll_choice()
        assert engine.lead_by_cpu(index) == Card("Rey", "Espadas")
    finally:
        server.stop()
