from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING, Optional

from .ai_bridge import CpuBridge, RequestKind, cpu_view
from .engine import GameEngine
from .models import AI_MODE, CPU_MODES, CpuMode, normalize_mode

if TYPE_CHECKING:
    from .mcp_server import McpServerThread


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def ask(prompt: str) -> str:
    """input() que sale limpiamente si se cierra la entrada (Ctrl+D) o se pulsa Ctrl+C."""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)


def print_instructions() -> None:
    text = """
== INSTRUCCIONES DEL JUEGO (BARAJA ESPAÑOLA) ==

- Se juega con 40 cartas: Espadas, Bastos, Copas y Oros.
- Objetivo: quedarte sin cartas antes que la CPU.
- Empieza cada partida con 4 cartas por jugador.
- La primera partida la abres tú; después abre quien ganó la anterior.

Flujo de una baza:
1) Quien tiene la salida juega una carta.
2) El rival responde:
   - Si tiene ese palo, está obligado a usarlo.
   - Si no lo tiene, roba hasta encontrarlo.
   - Si el mazo se acaba y no lo encuentra, toma la carta del rival.
3) Gana la baza la carta más fuerte y su dueño sale en la siguiente.
4) Si el rival no pudo responder, mantiene la salida quien abrió la baza.

Orden de fuerza:
- Espadas/Bastos: As < 2 < 3 < 4 < 5 < 6 < 7 < Sota < Caballo < Rey.
- Copas/Oros: Rey < Caballo < Sota < 7 < 6 < 5 < 4 < 3 < 2 < As.

Modos de la CPU (de más fácil a más difícil):
"""
    print(text.strip())
    for name, description in CPU_MODES.items():
        print(f"- {name.upper()}: {description}")
    print(
        "\nComandos al elegir carta:\n"
        "- número: índice de la carta.\n"
        "- 's': sugerencia.\n"
        "- 'h': historial de jugadas.\n"
        "- 'q': salir."
    )


class ConsoleGame:
    def __init__(self, mcp_port: Optional[int] = None) -> None:
        self.engine = GameEngine()
        self.mcp_port = mcp_port
        self.bridge: Optional[CpuBridge] = None
        self.mcp_server: Optional[McpServerThread] = None

    # ------------------------------------------------------------ IA por MCP

    def _ensure_ai_server(self) -> bool:
        if self.mcp_server is not None:
            return True
        from .mcp_server import start_ai_control

        try:
            self.bridge, self.mcp_server = start_ai_control(self.mcp_port)
        except Exception as exc:
            print(f"No se pudo activar el modo IA: {exc}")
            return False
        return True

    def _ai_choice(self, kind: RequestKind) -> Optional[int]:
        """Si la CPU la controla una IA por MCP, espera a que elija carta.

        Devuelve None (la CPU juega sola, como en modo Normal) si la IA no contesta a tiempo.
        """
        bridge = self.bridge
        if self.engine.cpu_mode != AI_MODE or bridge is None or not self.engine.cpu_legal_moves():
            return None
        assert self.mcp_server is not None
        bridge.request(kind, cpu_view(self.engine))
        estado = "" if bridge.ai_connected else " Aún no hay ninguna IA conectada."
        plazo = round(bridge.seconds_until_fallback() or 0)
        print(
            f"Esperando a que la IA juegue (MCP en {self.mcp_server.url}).{estado}\n"
            f"Si no juega en {plazo} s, la CPU jugará sola. Ctrl+C para salir."
        )
        try:
            while True:
                choice = bridge.wait_choice(timeout=0.5)
                if choice is not None:
                    return choice
                if bridge.seconds_until_fallback() == 0:
                    bridge.cancel_request()
                    print("La IA no ha contestado: la CPU juega sola esta vez.")
                    return None
        except KeyboardInterrupt:
            print()
            sys.exit(0)

    def _publish(self) -> None:
        if self.bridge is not None:
            self.bridge.publish(cpu_view(self.engine))

    def _show_status(self) -> None:
        st = self.engine.state
        print(f"== QUINQUIS (Modo {self.engine.cpu_mode.upper()}) ==")
        print(f"Victorias: {st.victories} | Derrotas: {st.defeats} | Empates: {st.draws}")
        print()
        print(f"Carta del Jugador: {st.table_player if st.table_player else '(Ninguna)'}")
        print(f"Carta de la CPU: {st.table_cpu if st.table_cpu else '(Ninguna)'}")
        print()
        print(f"Tu mano: {len(st.player_hand)} cartas | CPU: {len(st.cpu_hand)} cartas")
        print(f"Mazo restante: {len(st.deck)}")

    def _show_player_hand(self) -> None:
        print("\nTu mano:")
        for idx, card in enumerate(self.engine.state.player_hand):
            print(f"{idx}: {card}")

    def _print_history(self) -> None:
        print("\n=== HISTORIAL ===")
        if not self.engine.state.history:
            print("(Vacío)")
        else:
            for line in self.engine.state.history:
                print(line)
        print("=== FIN HISTORIAL ===")

    def _ask_player_card_index(self) -> int:
        hand = self.engine.state.player_hand
        while True:
            raw = ask("\nElige índice ('s'=sugerencia, 'h'=historial, 'q'=salir): ").strip().lower()
            if raw == "q":
                sys.exit(0)
            if raw == "h":
                self._print_history()
                continue
            if raw == "s":
                idx = self.engine.suggest_player_move()
                if idx is not None:
                    print(f"Sugerencia: {idx} ({hand[idx]}).")
                continue
            if raw.isdigit() and 0 <= int(raw) < len(hand):
                return int(raw)
            print("Entrada inválida.")

    def _player_responds(self) -> None:
        engine = self.engine
        lead = engine.state.table_cpu
        assert lead is not None
        suit = lead.palo

        if engine.player_must_draw_for_response():
            print(f"No tienes {suit}: robas del mazo.")
            while engine.player_can_draw_for_response():
                print(f"  Robas {engine.draw_one_for_player_response()}.")
            if engine.player_must_take_lead():
                engine.player_cannot_respond_take_lead()
                print(f"El mazo se acabó sin {suit}: te llevas {lead}.")
                return

        print(f"Debes responder con palo: {suit}")
        while True:
            self._show_player_hand()
            idx = self._ask_player_card_index()
            try:
                card = engine.respond_by_player(idx)
            except ValueError as exc:
                print(str(exc))
                continue
            print(f"Has respondido con {card}.")
            return

    def _play_trick(self) -> None:
        engine = self.engine
        if engine.state.turn_player:
            print("\n[Tu turno para SALIR]")
            self._show_player_hand()
            card = engine.lead_by_player(self._ask_player_card_index())
            print(f"Has salido con {card}.")

            print("\n[La CPU responde]")
            drawn, cpu_card, responded = engine.respond_by_cpu(self._ai_choice("responder"))
            if drawn:
                print(f"La CPU roba {len(drawn)} carta(s).")
            if responded:
                print(f"La CPU responde con {cpu_card}.")
            else:
                print("La CPU no pudo responder y toma tu carta.")
        else:
            print("\n[La CPU sale]")
            print(f"La CPU ha salido con {engine.lead_by_cpu(self._ai_choice('salir'))}.")
            print("\n[Tu turno para RESPONDER]")
            self._player_responds()

        summary = engine.resolve_trick()
        self._publish()
        print()
        self._show_status()
        print(f"\n[{summary.note}]")
        ask("\n[Pulsa ENTER para la siguiente baza]")
        engine.clear_table()

    def play_match(self, mode: CpuMode) -> str:
        if self.bridge is not None:
            self.bridge.new_match()
        self.engine.new_match(mode=mode)
        while True:
            clear_screen()
            self._show_status()
            if mode == AI_MODE and self.mcp_server is not None:
                print(f"IA conectable por MCP en {self.mcp_server.url}")
            end = self.engine.check_match_end()
            self._publish()
            if end is not None:
                if end == "Jugador":
                    print("\n¡Ganaste! Te quedaste sin cartas primero.")
                elif end == "CPU":
                    print("\nLa CPU se quedó sin cartas antes. Derrota.")
                else:
                    print("\nEmpate: ambos se quedaron sin cartas.")
                return end

            self._play_trick()

    def main_menu(self) -> None:
        modes = list(CPU_MODES)
        exit_option = str(len(modes) + 1)
        while True:
            clear_screen()
            st = self.engine.state
            print("========================================")
            print("        BIENVENIDO A QUINQUIS           ")
            print("========================================")
            print(f"Victorias: {st.victories} | Derrotas: {st.defeats} | Empates: {st.draws}\n")
            print("0) Instrucciones")
            for number, name in enumerate(modes, start=1):
                print(f"{number}) Modo {name.upper()} - {CPU_MODES[name]}")
            print(f"{exit_option}) Salir")
            option = ask("Elige una opción: ").strip()

            if option == "0":
                clear_screen()
                print_instructions()
                ask("\n[ENTER para volver al menú]")
                continue
            if option == exit_option:
                return
            if not option.isdigit() or not 1 <= int(option) <= len(modes):
                print("Opción inválida.")
                ask("[ENTER] para continuar.")
                continue

            self.play_mode(modes[int(option) - 1])  # type: ignore[arg-type]

    def play_mode(self, mode: CpuMode) -> None:
        """Juega partidas en `mode` hasta que el jugador no quiera repetir."""
        if mode == AI_MODE and not self._ensure_ai_server():
            ask("[ENTER] para continuar.")
            return
        while True:
            self.play_match(mode)
            again = ask("\n¿Jugar otra partida en el mismo modo? (s/n): ").strip().lower()
            if again != "s":
                break


def run_console(mcp_port: Optional[int] = None, mode: Optional[str] = None) -> None:
    """Abre el menú. Con `mode` empieza directamente una partida en ese modo y el menú sale después."""
    game = ConsoleGame(mcp_port=mcp_port)
    if mode is not None:
        game.play_mode(normalize_mode(mode))
    game.main_menu()
