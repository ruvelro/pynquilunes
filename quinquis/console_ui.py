from __future__ import annotations

import os
import sys

from .engine import GameEngine
from .models import CpuMode


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def print_instructions() -> None:
    text = """
== INSTRUCCIONES DEL JUEGO (BARAJA ESPAÃ‘OLA) ==

- Se juega con 40 cartas: Espadas, Bastos, Copas y Oros.
- Objetivo: quedarte sin cartas antes que la CPU.
- Empieza cada partida con 4 cartas por jugador.

Flujo de una baza:
1) Quien tiene la salida juega una carta.
2) El rival responde:
   - Si tiene ese palo, estÃ¡ obligado a usarlo.
   - Si no lo tiene, roba hasta encontrarlo.
   - Si el mazo se acaba y no lo encuentra, toma la carta del rival.
3) Si ambos juegan el mismo palo, gana la carta mÃ¡s fuerte.
4) Si son palos distintos, mantiene la salida quien abriÃ³ la baza.

Orden de fuerza:
- Espadas/Bastos: As < 2 < 3 < 4 < 5 < 6 < 7 < Sota < Caballo < Rey.
- Copas/Oros: Rey < Caballo < Sota < 7 < 6 < 5 < 4 < 3 < 2 < As.

IA de CPU al responder:
- Si puede ganar, juega la carta mÃ¡s baja que aÃºn gana.
- Si no puede ganar, descarta la carta mÃ¡s baja de ese palo.
- En modo ABUELO, tambiÃ©n evalÃºa la prÃ³xima baza con informaciÃ³n completa
  para decidir una respuesta mÃ¡s favorable.

Comandos:
- En selecciÃ³n de carta: Ã­ndice numÃ©rico.
- 'h': mostrar historial de jugadas.
- 'q': salir.
"""
    print(text.strip())


class ConsoleGame:
    def __init__(self) -> None:
        self.engine = GameEngine()
        self.player_starts_next_match = True

    def _show_status(self, mode: CpuMode) -> None:
        st = self.engine.state
        print(f"== CARTAS (Modo {mode.upper()}) ==")
        print(
            f"Victorias: {st.victories} | Derrotas: {st.defeats} | Empates: {st.draws}"
        )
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
            print("(VacÃ­o)")
        else:
            for line in self.engine.state.history:
                print(line)
        print("=== FIN HISTORIAL ===")

    def _ask_player_card_index(self) -> int:
        while True:
            raw = input("\nElige Ã­ndice ('h'=historial, 'q'=salir): ").strip().lower()
            if raw == "q":
                sys.exit(0)
            if raw == "h":
                self._print_history()
                continue
            if raw.isdigit():
                idx = int(raw)
                if 0 <= idx < len(self.engine.state.player_hand):
                    return idx
            print("Entrada invÃ¡lida.")

    def _play_until_trick_ends(self) -> None:
        st = self.engine.state

        if st.table_player is None and st.table_cpu is None:
            if st.turn_player:
                print("\n[Tu turno para SALIR]")
                self._show_player_hand()
                idx = self._ask_player_card_index()
                card = self.engine.lead_by_player(idx)
                print(f"Has salido con {card}.")
            else:
                print("\n[La CPU sale]")
                card = self.engine.lead_by_cpu()
                print(f"La CPU ha salido con {card}.")

        st = self.engine.state
        if st.table_player is not None and st.table_cpu is None:
            print("\n[La CPU responde]")
            drawn, card, responded = self.engine.respond_by_cpu()
            if drawn:
                print(f"La CPU roba {len(drawn)} carta(s).")
            if responded and card:
                print(f"La CPU responde con {card}.")
            else:
                print("La CPU no pudo responder y toma tu carta.")

        elif st.table_cpu is not None and st.table_player is None:
            print("\n[Tu turno para RESPONDER]")
            suit = st.table_cpu.palo
            if any(c.palo == suit for c in st.player_hand):
                print(f"Debes responder con palo: {suit}")
                while True:
                    self._show_player_hand()
                    idx = self._ask_player_card_index()
                    try:
                        _, card, _ = self.engine.respond_by_player(idx)
                        print(f"Has respondido con {card}.")
                        break
                    except ValueError as exc:
                        print(str(exc))
            else:
                drawn, card, responded = self.engine.respond_by_player()
                if drawn:
                    print(f"Has robado {len(drawn)} carta(s).")
                if responded and card:
                    print(f"Has respondido con {card}.")
                else:
                    print("No pudiste responder y tomas la carta de la CPU.")

        summary = self.engine.resolve_trick()
        self._show_status(self.engine.cpu_mode)
        print(f"\n[{summary.note}]")
        input("\n[Pulsa ENTER para la siguiente baza]")
        self.engine.clear_table()

    def play_match(self, mode: CpuMode) -> str:
        self.engine.new_match(mode=mode, player_starts=self.player_starts_next_match)
        while True:
            clear_screen()
            self._show_status(mode)
            end = self.engine.check_match_end()
            if end is not None:
                if end == "Jugador":
                    print("\nÂ¡Ganaste! Te quedaste sin cartas primero.")
                elif end == "CPU":
                    print("\nLa CPU se quedÃ³ sin cartas antes. Derrota.")
                else:
                    print("\nEmpate: ambos se quedaron sin cartas.")
                return end

            self._play_until_trick_ends()

    def main_menu(self) -> None:
        while True:
            clear_screen()
            st = self.engine.state
            print("========================================")
            print("        BIENVENIDO A QUINQUIS           ")
            print("========================================")
            print(f"Victorias: {st.victories} | Derrotas: {st.defeats} | Empates: {st.draws}\n")
            print("0) Instrucciones")
            print("1) Modo DEFENSIVO")
            print("2) Modo NORMAL")
            print("3) Modo AGRESIVO")
            print("4) Modo ABUELO (usa informacion oculta)")
            print("5) Salir")
            option = input("Elige una opciÃ³n: ").strip()

            if option == "0":
                clear_screen()
                print_instructions()
                input("\n[ENTER para volver al menÃº]")
                continue
            if option == "5":
                return

            mode: CpuMode
            if option == "1":
                mode = "defensivo"
            elif option == "2":
                mode = "normal"
            elif option == "3":
                mode = "agresivo"
            elif option == "4":
                mode = "abuelo"
            else:
                print("OpciÃ³n invÃ¡lida.")
                input("[ENTER] para continuar.")
                continue

            while True:
                result = self.play_match(mode)
                if result == "Jugador":
                    self.player_starts_next_match = True
                elif result == "CPU":
                    self.player_starts_next_match = False
                again = input("\nÂ¿Jugar otra partida en el mismo modo? (s/n): ").strip().lower()
                if again != "s":
                    break


def run_console() -> None:
    ConsoleGame().main_menu()


