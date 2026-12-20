from __future__ import annotations

import argparse
import sys

from quinquis.models import CPU_MODES

INSTALL_HINT = 'Instala las dependencias con:  python -m pip install -e ".[dev]"'


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Quinquis - Juego de cartas")
    parser.add_argument(
        "--ui",
        choices=("ask", "console", "gui", "gui_cards"),
        default="ask",
        help="Interfaz: console, gui (ventana sencilla) o gui_cards (cartas dibujadas). Por defecto pregunta.",
    )
    parser.add_argument(
        "--mode",
        choices=(*CPU_MODES, "facil"),
        default="normal",
        help="Modo inicial de la CPU en las GUI ('facil' equivale a 'defensivo'; "
        "'ia': una IA externa controla a la CPU por MCP).",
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
    print("1) GUI sencilla")
    print("2) GUI con cartas")
    print("3) Consola")
    try:
        choice = input("Opción [1]: ").strip()
    except EOFError:
        return "console"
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

    # Cada interfaz se importa solo si se usa: la consola no necesita tkinter ni Pillow.
    if ui == "console":
        from quinquis.console_ui import run_console

        run_console(mcp_port=args.mcp_port)
        return

    if ui == "gui" and args.mode == "ia":
        print("El modo 'ia' usa la GUI con cartas (gui_cards).")
        ui = "gui_cards"

    try:
        if ui == "gui":
            from quinquis.gui_simple import run_simple_gui as run
        else:
            from quinquis.gui import run_gui as run
    except ImportError as exc:
        missing = exc.name or str(exc)
        if missing in ("tkinter", "_tkinter"):
            hint = (
                "Este Python no trae tkinter. En macOS con Homebrew: brew install python-tk; "
                "en Debian/Ubuntu: sudo apt install python3-tk."
            )
        else:
            hint = INSTALL_HINT
        sys.exit(
            f"No se puede abrir la interfaz gráfica: falta '{missing}'.\n{hint}\n"
            "Mientras tanto puedes jugar con:  python main.py --ui console"
        )

    if ui == "gui_cards":
        run(mode=args.mode, mcp_port=args.mcp_port)
    else:
        run(mode=args.mode)


if __name__ == "__main__":
    main()
