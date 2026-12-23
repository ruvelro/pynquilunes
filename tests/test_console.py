import random

import pytest

from quinquis import console_ui
from quinquis.console_ui import ConsoleGame


def _scripted_player(game: ConsoleGame, monkeypatch: pytest.MonkeyPatch, extra: list[str] | None = None) -> list[str]:
    """Sustituye el teclado: juega siempre la carta sugerida. Devuelve las preguntas hechas."""
    prompts: list[str] = []
    queued = list(extra or [])

    def fake_ask(prompt: str) -> str:
        prompts.append(prompt)
        if "Elige índice" not in prompt:
            return ""
        if queued:
            return queued.pop(0)
        return str(game.engine.suggest_player_move())

    monkeypatch.setattr(console_ui, "ask", fake_ask)
    monkeypatch.setattr(console_ui, "clear_screen", lambda: None)
    return prompts


@pytest.mark.parametrize("seed", range(5))
def test_console_plays_a_full_match(seed: int, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    game = ConsoleGame()
    game.engine.rng = random.Random(seed)
    _scripted_player(game, monkeypatch)

    result = game.play_match("normal")

    st = game.engine.state
    assert result in ("Jugador", "CPU", "Empate")
    assert st.victories + st.defeats + st.draws == 1
    assert len(st.player_hand) + len(st.cpu_hand) + len(st.deck) + len(st.discard) == 40
    out = capsys.readouterr().out
    assert "Resultado de baza" not in out  # el historial solo se imprime con 'h'
    assert "[Gana la baza" in out or "conserva la salida" in out


def test_console_card_prompt_handles_help_commands_and_bad_input(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    game = ConsoleGame()
    game.engine.rng = random.Random(1)
    game.engine.new_match(mode="normal", player_starts=True)
    _scripted_player(game, monkeypatch, extra=["99", "x", "h", "s", "0"])

    assert game._ask_player_card_index() == 0

    out = capsys.readouterr().out
    assert out.count("Entrada inválida.") == 2
    assert "=== HISTORIAL ===" in out
    assert "Sugerencia:" in out


def test_console_quit_command_exits(monkeypatch: pytest.MonkeyPatch) -> None:
    game = ConsoleGame()
    game.engine.new_match(mode="normal", player_starts=True)
    _scripted_player(game, monkeypatch, extra=["q"])
    with pytest.raises(SystemExit):
        game._ask_player_card_index()


def test_console_menu_shows_instructions_rejects_bad_option_and_exits(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    answers = iter(["0", "", "99", "", "6"])  # instrucciones, opción inválida y «Salir»
    monkeypatch.setattr(console_ui, "ask", lambda _prompt: next(answers))
    monkeypatch.setattr(console_ui, "clear_screen", lambda: None)

    ConsoleGame().main_menu()

    out = capsys.readouterr().out
    assert "INSTRUCCIONES DEL JUEGO" in out
    assert "Opción inválida." in out
    assert next(answers, None) is None


def test_console_starts_in_the_requested_mode_and_then_opens_the_menu(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    played: list[str] = []

    def fake_match(self: ConsoleGame, mode: str) -> str:
        played.append(mode)
        return "Empate"

    # Tras la partida: «n» a jugar otra y, ya en el menú, «Salir».
    monkeypatch.setattr(console_ui, "ask", lambda prompt: "6" if "Elige una opción" in prompt else "n")
    monkeypatch.setattr(console_ui, "clear_screen", lambda: None)
    monkeypatch.setattr(ConsoleGame, "play_match", fake_match)

    console_ui.run_console(mode="facil")

    assert played == ["defensivo"]
    assert "BIENVENIDO A QUINQUIS" in capsys.readouterr().out


def test_console_shows_an_empty_table_after_a_card_is_taken(monkeypatch: pytest.MonkeyPatch) -> None:
    from quinquis.models import Card

    game = ConsoleGame()
    engine = game.engine
    engine.new_match(mode="normal", player_starts=True)
    st = engine.state
    st.player_hand, st.cpu_hand, st.deck = [Card("7", "Espadas"), Card("2", "Oros")], [Card("As", "Copas")], []
    engine.lead_by_player(0)
    engine.respond_by_cpu()

    assert st.table_player is None and st.lead_taken
    assert st.cpu_hand.count(Card("7", "Espadas")) == 1
    summary = engine.resolve_trick()
    assert summary.player_card == Card("7", "Espadas") and summary.winner == "Jugador"
