from __future__ import annotations

import argparse

from quinquis.console_ui import run_console
from quinquis.gui_simple import run_simple_gui


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Quinquis - Juego de cartas")
    parser.add_argument(
        "--ui",
        choices=("ask", "console", "gui", "gui_cards"),
        default="ask",
        help="Interfaz a usar (default: ask).",
    )
    parser.add_argument(
        "--mode",
        choices=("normal", "agresivo", "defensivo", "abuelo", "facil", "ia"),
        default="normal",
        help="Modo CPU inicial en GUI. 'ia': una IA externa controla a la CPU por MCP.",
    )
    parser.add_argument(
        "--mcp-port",
        type=int,
        default=8765,
        help="Puerto del servidor MCP del modo 'ia' (default: 8765).",
    )
    return parser.parse_args()


def ask_ui_choice() -> str:
    print("Selecciona interfaz:")
    print("1) GUI por defecto")
    print("2) GUI con cartas")
    print("3) Consola")
    choice = input("Opción [1]: ").strip()
    if choice == "2":
        return "gui_cards"
    if choice == "3":
        return "console"
    return "gui"


def main() -> None:
    args = parse_args()
    ui = args.ui
    if ui == "ask":
        ui = ask_ui_choice()

    if ui == "gui" and args.mode == "ia":
        print("El modo 'ia' usa la GUI con cartas (gui_cards).")
        ui = "gui_cards"

    if ui == "gui":
        run_simple_gui(mode=args.mode)  # type: ignore[arg-type]
        return
    if ui == "gui_cards":
        from quinquis.gui import run_gui

        run_gui(mode=args.mode, mcp_port=args.mcp_port)  # type: ignore[arg-type]
        return
    run_console(mcp_port=args.mcp_port)


if __name__ == "__main__":
    main()
