from __future__ import annotations

import argparse
import sys

from .models import CPU_MODES, CpuMode

INSTALL_HINT = "Instala lo que falta con:  python -m pip install pillow"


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
        default=None,
        help="Modo de la CPU con el que se empieza ('facil' equivale a 'defensivo'; 'ia': una IA externa "
        "controla a la CPU por MCP). Por defecto, 'normal' en las ventanas y el menú en la consola.",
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
        from .console_ui import run_console

        run_console(mcp_port=args.mcp_port, mode=args.mode)
        return

    mode: CpuMode = args.mode or "normal"
    try:
        if ui == "gui":
            from .gui_simple import run_simple_gui
        else:
            from .gui import run_gui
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
            "Mientras tanto puedes jugar con:  quinquis --ui console"
        )

    if ui == "gui_cards":
        run_gui(mode=mode, mcp_port=args.mcp_port)
    else:
        run_simple_gui(mode=mode, mcp_port=args.mcp_port)


if __name__ == "__main__":
    main()
