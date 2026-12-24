"""Tests de humo de las dos ventanas. Se saltan si no hay tkinter, Pillow o pantalla."""

import random
import time
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest

tk = pytest.importorskip("tkinter")


def _pump(root, done: Callable[[], bool], step: Callable[[], None], seconds: float = 20.0) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "la partida no ha terminado a tiempo"
        root.update()
        step()


def _cards_in_play(engine) -> int:
    st = engine.state
    return len(st.player_hand) + len(st.cpu_hand) + len(st.deck) + len(st.discard)


@pytest.fixture
def cards_gui(monkeypatch: pytest.MonkeyPatch) -> Iterator:
    pytest.importorskip("PIL.ImageTk")
    from quinquis import gui

    # Sin esperas: las animaciones y pausas se encadenan al momento.
    original_queue = gui.QuinquisGUI._queue
    monkeypatch.setattr(gui.QuinquisGUI, "_queue", lambda self, _delay, callback: original_queue(self, 0, callback))
    try:
        window = gui.QuinquisGUI(mode="normal")
    except tk.TclError as exc:
        pytest.skip(f"sin pantalla: {exc}")
    window.root.update()
    yield window
    window.root.destroy()


def test_cards_gui_loads_every_card_from_the_packaged_deck(cards_gui) -> None:
    from quinquis.engine import GameEngine

    images = cards_gui.images
    assert images._image_path(None).exists()
    for card in GameEngine.build_deck():
        assert images._image_path(card).exists(), card
        assert images.get(card, 100).width() == 100


def test_cards_gui_drops_images_of_old_sizes(cards_gui) -> None:
    images = cards_gui.images
    images.use_sizes(100, 55)
    images.get(None, 100)
    images.shadow(100)
    images.use_sizes(120, 66)
    assert not images._tk and not images._shadows


def test_cards_gui_plays_a_full_match(cards_gui) -> None:
    window = cards_gui
    engine = window.engine
    engine.rng = random.Random(3)
    window.new_match()

    def step() -> None:
        if window.busy:
            return
        if engine.player_can_draw_for_response():
            window.draw_card()
        elif engine.player_must_take_lead():
            window.take_card()
        elif window._waiting_for_card():
            window.suggest()
            window.confirm()

    _pump(window.root, lambda: window.show_result, step)

    assert engine.state.match_result in ("Jugador", "CPU", "Empate")
    assert _cards_in_play(engine) == 40


def test_simple_gui_plays_a_full_match(monkeypatch: pytest.MonkeyPatch) -> None:
    from quinquis import gui_simple

    shown: list[str] = []
    monkeypatch.setattr(gui_simple.messagebox, "showinfo", lambda _title, text: shown.append(text))
    try:
        window = gui_simple.QuinquisSimpleGUI(mode="agresivo")
    except tk.TclError as exc:
        pytest.skip(f"sin pantalla: {exc}")
    engine = window.engine

    def step() -> None:
        if engine.player_can_draw_for_response():
            window.draw_card()
        else:
            window.suggest()
            window.play_selected()

    try:
        _pump(window.root, lambda: engine.state.match_result is not None, step)
    finally:
        window.root.destroy()

    assert shown and shown[0].startswith("Resultado:")
    assert _cards_in_play(engine) == 40


def test_simple_gui_ia_mode_plays_alone_when_no_ai_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    from quinquis import ai_bridge, gui_simple
    from quinquis.ai_bridge import CpuBridge

    monkeypatch.setattr(ai_bridge, "NO_AI_TIMEOUT", 0.3)
    bridge = CpuBridge()
    server = SimpleNamespace(url="http://127.0.0.1:0/mcp")
    monkeypatch.setattr("quinquis.mcp_server.start_ai_control", lambda _port=None: (bridge, server))
    try:
        window = gui_simple.QuinquisSimpleGUI(mode="ia")
    except tk.TclError as exc:
        pytest.skip(f"sin pantalla: {exc}")
    engine = window.engine
    try:
        assert window.mode == "ia" and list(window.mode_box["values"])[-1] == "ia"
        window.suggest()
        window.play_selected()  # el jugador sale; la IA debe responder y no hay ninguna
        if engine.cpu_legal_moves():
            assert window.waiting_ai and "Ninguna IA conectada" in window.info.get()
            window.play_selected()  # ignorado mientras se espera
        _pump(window.root, lambda: not window.waiting_ai and len(engine.state.history) >= 3, lambda: None, seconds=5)
    finally:
        window.root.destroy()

    assert bridge.waiting_for_ai is False
    assert any(line.startswith("Resultado de baza") for line in engine.state.history)


def test_cards_gui_arrow_keys_select_a_playable_card_and_enter_plays_it(cards_gui) -> None:
    window = cards_gui
    engine = window.engine
    engine.new_match(mode="normal", player_starts=True)
    window._begin_trick()
    hand = list(engine.state.player_hand)

    window.move_selection(1)
    assert window.hint_index == 0
    window.move_selection(-1)
    assert window.hint_index == len(hand) - 1
    window.confirm()

    assert engine.state.table_player == hand[-1] or hand[-1] in engine.state.discard + engine.state.cpu_hand


def test_cards_gui_uses_a_font_the_system_has(cards_gui) -> None:
    from tkinter import font as tkfont

    from quinquis import gui

    assert gui.FONT == "TkDefaultFont" or gui.FONT in tkfont.families(cards_gui.root)
