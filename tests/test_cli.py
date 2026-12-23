import sys
from types import SimpleNamespace

import pytest

from quinquis import cli


def _run(monkeypatch: pytest.MonkeyPatch, *argv: str) -> None:
    monkeypatch.setattr(sys, "argv", ["quinquis", *argv])
    cli.main()


def test_console_ui_gets_the_mcp_port(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr("quinquis.console_ui.run_console", lambda **kw: calls.append(kw))
    _run(monkeypatch, "--ui", "console", "--mcp-port", "9001")
    assert calls == [{"mcp_port": 9001, "mode": None}]


def test_console_ui_gets_the_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr("quinquis.console_ui.run_console", lambda **kw: calls.append(kw))
    _run(monkeypatch, "--ui", "console", "--mode", "abuelo")
    assert calls == [{"mcp_port": 8765, "mode": "abuelo"}]


def test_simple_gui_gets_the_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    fake = SimpleNamespace(run_simple_gui=lambda **kw: calls.append(kw))
    monkeypatch.setitem(sys.modules, "quinquis.gui_simple", fake)
    _run(monkeypatch, "--ui", "gui", "--mode", "abuelo")
    assert calls == [{"mode": "abuelo", "mcp_port": 8765}]


def test_cards_gui_defaults_to_normal_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    fake = SimpleNamespace(run_gui=lambda **kw: calls.append(kw))
    monkeypatch.setitem(sys.modules, "quinquis.gui", fake)
    _run(monkeypatch, "--ui", "gui_cards")
    assert calls == [{"mode": "normal", "mcp_port": 8765}]


def test_missing_gui_dependency_exits_with_a_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "quinquis.gui", None)  # hace fallar el import
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, "--ui", "gui_cards")
    assert "--ui console" in str(exc.value)


def test_ask_ui_choice_defaults_to_simple_gui_and_survives_closed_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", lambda _prompt: "")
    assert cli.ask_ui_choice() == "gui"
    monkeypatch.setattr("builtins.input", lambda _prompt: "2")
    assert cli.ask_ui_choice() == "gui_cards"

    def closed(_prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", closed)
    assert cli.ask_ui_choice() == "console"
