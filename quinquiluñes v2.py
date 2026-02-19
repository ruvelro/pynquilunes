import random
import sys
import os

# ===============================================================
#  CONSTANTES Y ORDEN DE CARTAS
# ===============================================================

PALOS_EB = ("Espadas", "Bastos")
PALOS_CO = ("Copas", "Oros")

# Valores con nombres completos
ORDEN_EB = ["As", "2", "3", "4", "5", "6", "7", "Sota", "Caballo", "Rey"]   # Espadas/Bastos
ORDEN_CO = ["Rey", "Caballo", "Sota", "7", "6", "5", "4", "3", "2", "As"]   # Copas/Oros

def limpiar_pantalla():
    os.system('cls' if os.name == 'nt' else 'clear')


# ===============================================================
#  CLASES
# ===============================================================

class Card:
    """Representa una carta (valor + palo)."""
    def __init__(self, valor, palo):
        self.valor = valor
        self.palo = palo

    def __str__(self):
        return f"{self.valor}-{self.palo}"

    def valor_carta(self):
        """Índice [0..9], donde mayor => más fuerte."""
        if self.palo in PALOS_EB:
            return ORDEN_EB.index(self.valor)
        else:
            return ORDEN_CO.index(self.valor)


class Deck:
    """Baraja de 40 cartas mezclada."""
    def __init__(self):
        self.cartas = []
        self._crear_baraja()
        random.shuffle(self.cartas)

    def _crear_baraja(self):
        for palo in PALOS_EB:
            for valor in ORDEN_EB:
                self.cartas.append(Card(valor, palo))
        for palo in PALOS_CO:
            for valor in ORDEN_CO:
                self.cartas.append(Card(valor, palo))

    def robar(self):
        if len(self.cartas) > 0:
            return self.cartas.pop()
        return None

    def __len__(self):
        return len(self.cartas)


class Player:
    """Jugador (humano o CPU)."""
    def __init__(self, name="Jugador", mode="facil", is_cpu=False):
        self.name = name
        self.mode = mode
        self.is_cpu = is_cpu
        self.hand = []

    def add_card(self, card):
        self.hand.append(card)

    def remove_card(self, card):
        if card in self.hand:
            self.hand.remove(card)

    def has_palo(self, palo):
        return any(c.palo == palo for c in self.hand)

    def choose_card_to_play(self, palo_salida=None, carta_oponente=None, mano_oponente=None):
        """Lógica de la CPU. Si es humano, devolvemos None."""
        if not self.is_cpu:
            return None

        if palo_salida:
            # Responder
            mismas = [c for c in self.hand if c.palo == palo_salida]
            if not mismas:
                return None  # no puede responder
            if self.mode == "facil":
                return random.choice(mismas)
            elif self.mode == "normal" and carta_oponente:
                # busca superar
                cartas_que_ganan = [c for c in mismas if c.valor_carta() > carta_oponente.valor_carta()]
                if cartas_que_ganan:
                    cartas_que_ganan.sort(key=lambda x: x.valor_carta())
                    return cartas_que_ganan[0]
                else:
                    return random.choice(mismas)
            elif self.mode == "abuelo" and mano_oponente is not None:
                # trampas
                mejor_carta = None
                max_superadas = -1
                for c_cpu in mismas:
                    superadas = 0
                    if carta_oponente and c_cpu.valor_carta() > carta_oponente.valor_carta():
                        superadas += 1
                    for c_op in mano_oponente:
                        if c_op.palo == palo_salida and c_cpu.valor_carta() > c_op.valor_carta():
                            superadas += 1
                    if superadas > max_superadas:
                        max_superadas = superadas
                        mejor_carta = c_cpu
                return mejor_carta if mejor_carta else random.choice(mismas)
            else:
                return random.choice(mismas)
        else:
            # CPU sale
            if self.mode == "facil":
                return random.choice(self.hand)
            elif self.mode in ("normal", "abuelo"):
                ordenada = sorted(self.hand, key=lambda x: x.valor_carta(), reverse=True)
                return ordenada[0]
            else:
                return random.choice(self.hand)


# ===============================================================
#  CLASE GAME
# ===============================================================

class Game:
    """
    Orquesta el juego.  
    Muestra "Carta del Jugador" y "Carta de la CPU" **inmediatamente** 
    después de que cada uno juega, para que esté visible antes de la siguiente ronda.
    """
    def __init__(self):
        self.victorias = 0
        self.derrotas = 0
        self.empates = 0

        self.player = Player(name="Jugador", is_cpu=False)
        self.cpu = Player(name="CPU", mode="facil", is_cpu=True)

        self.deck = None
        self.turn_player = True  # True=player, False=cpu
        self.historial = []

        self.carta_jugador = None
        self.carta_cpu = None

    def imprimir_instrucciones(self):
        texto = """
== INSTRUCCIONES DEL JUEGO (BARAJA ESPAÑOLA) ==

- 40 cartas: Palos (Espadas, Bastos, Copas, Oros).
- Objetivo: quedarte sin cartas antes que el rival.
- Cada ronda: 
  * Quien tiene turno 'sale'. 
  * Luego el otro 'responde' (o roba).
  * Si palos coinciden, se comparan fuerzas.
  * Pulsa ENTER al final de cada ronda.
- Historial consultable pulsando 'h' cuando eliges tu carta.
"""
        print(texto.strip())

    def crear_partida(self, modo_cpu="facil", inicia_jugador=True):
        self.deck = Deck()
        self.player.hand.clear()
        self.cpu.hand.clear()
        for _ in range(4):
            self.player.add_card(self.deck.robar())
            self.cpu.add_card(self.deck.robar())

        self.cpu.mode = modo_cpu
        self.turn_player = inicia_jugador
        self.historial.clear()

        self.carta_jugador = None
        self.carta_cpu = None

    def mostrar_historial(self):
        print("\n=== HISTORIAL ===")
        if not self.historial:
            print("(Vacío)")
        else:
            for linea in self.historial:
                print(linea)
        print("=== FIN HISTORIAL ===")

    def add_to_historial(self, texto):
        self.historial.append(texto)

    def mostrar_estado_ronda(self):
        """
        Muestra en pantalla:
         - Carta del Jugador 
         - Carta de la CPU
         - Tamaño de mano de ambos
         - Mazo 
        """
        print(f"\nCarta del Jugador: {self.carta_jugador if self.carta_jugador else '(Ninguna)'}")
        print(f"Carta de la CPU: {self.carta_cpu if self.carta_cpu else '(Ninguna)'}")

        print(f"\nTu mano: {len(self.player.hand)} cartas.  CPU: {len(self.cpu.hand)} cartas.")
        print(f"Mazo restante: {len(self.deck)} carta(s).")

    def mostrar_mano_jugador(self):
        print("\nTu mano:")
        for i, c in enumerate(self.player.hand):
            print(f"{i}: {c}")

    def input_carta_jugador(self):
        """Pide índice. 'h' = historial, 'q' = salir."""
        while True:
            eleccion = input("\nElige índice ('h'=historial, 'q'=salir): ")
            if eleccion.lower() == 'q':
                sys.exit("Saliendo del juego.")
            if eleccion.lower() == 'h':
                self.mostrar_historial()
                continue
            if eleccion.isdigit():
                idx = int(eleccion)
                if 0 <= idx < len(self.player.hand):
                    return idx
            print("Entrada inválida.")

    def robar_hasta_encontrar_palo(self, pl: Player, palo):
        robadas = []
        while len(self.deck) > 0:
            c = self.deck.robar()
            pl.hand.append(c)
            robadas.append(c)
            if c.palo == palo:
                return robadas, c
        return robadas, None

    def check_fin_partida(self):
        pj = len(self.player.hand)
        pc = len(self.cpu.hand)
        if pj == 0 and pc == 0:
            print("\n¡Empate! Ambos sin cartas.")
            self.empates += 1
            return "Empate"
        elif pj == 0:
            print("\n¡Ganaste! Te quedaste sin cartas primero.")
            self.victorias += 1
            return "Jugador"
        elif pc == 0:
            print("\nLa CPU se quedó sin cartas antes... ¡Derrota!")
            self.derrotas += 1
            return "CPU"
        return None

    def run_partida(self, modo="facil", inicia_jugador=True):
        """Bucle principal de la partida."""
        self.crear_partida(modo_cpu=modo, inicia_jugador=inicia_jugador)

        while True:
            limpiar_pantalla()
            print(f"== CARTAS (Modo {modo.upper()}) ==")
            print(f"Victorias: {self.victorias}, Derrotas: {self.derrotas}, Empates: {self.empates}")

            fin = self.check_fin_partida()
            if fin is not None:
                return fin

            # Muestra estado de la ronda antes de la jugada
            self.mostrar_estado_ronda()

            # Realiza una jugada
            self.jugada()

    def jugada(self):
        """
        Una jugada: 
         - Si no hay carta_jugador/carta_cpu => 'sale' el del turno
         - Si ya jugó 1 => responde el otro
         - Al final de la 2ª jugada, se compara y se hace ENTER
        """
        if not self.carta_jugador and not self.carta_cpu:
            # Nadie ha jugado => SALE quien tenga turno
            if self.turn_player:
                self.carta_jugador = self.jugador_sale()
            else:
                self.carta_cpu = self.cpu_sale()

            # Tras salir, actualizamos la parte superior en tiempo real
            self.mostrar_estado_ronda()

        elif self.carta_jugador and not self.carta_cpu:
            # Falta que CPU responda
            self.cpu_responde()
            # Volvemos a mostrar estado de la ronda
            self.mostrar_estado_ronda()

            self.comparar_ronda()
            input("\n[Pulsa ENTER para la siguiente ronda]")
            self.limpiar_ronda()

        elif not self.carta_jugador and self.carta_cpu:
            # Falta que jugador responda
            self.jugador_responde()
            self.mostrar_estado_ronda()

            self.comparar_ronda()
            input("\n[Pulsa ENTER para la siguiente ronda]")
            self.limpiar_ronda()

        else:
            # Caso raro (ambos jugaron ya)
            self.limpiar_ronda()

    def jugador_sale(self):
        print("\n[Tu turno para SALIR]")
        self.mostrar_mano_jugador()
        idx = self.input_carta_jugador()
        carta_elegida = self.player.hand[idx]
        self.player.remove_card(carta_elegida)
        self.add_to_historial(f"Jugador SALE con {carta_elegida}")
        self.turn_player = False
        return carta_elegida

    def cpu_sale(self):
        print("\n[La CPU SALE]")
        carta_elegida = self.cpu.choose_card_to_play(
            palo_salida=None,
            mano_oponente=self.player.hand
        )
        self.cpu.remove_card(carta_elegida)
        self.add_to_historial(f"CPU SALE con {carta_elegida}")
        print(f"La CPU ha salido con {carta_elegida}.")
        self.turn_player = True
        return carta_elegida

    def jugador_responde(self):
        print("\n[Tu turno para RESPONDER]")
        palo_salida = self.carta_cpu.palo
        if self.player.has_palo(palo_salida):
            print(f"Tienes que responder con el palo: {palo_salida}")
            while True:
                self.mostrar_mano_jugador()
                idx = self.input_carta_jugador()
                carta_resp = self.player.hand[idx]
                if carta_resp.palo == palo_salida:
                    self.player.remove_card(carta_resp)
                    self.carta_jugador = carta_resp
                    self.add_to_historial(f"Jugador RESPONDE con {carta_resp}")
                    print(f"Has jugado {carta_resp}.")
                    break
                else:
                    print("Ese palo no coincide, reintenta.")
        else:
            print("No tienes ese palo. Robas hasta encontrarlo (o se acaba el mazo).")
            robadas, found = self.robar_hasta_encontrar_palo(self.player, palo_salida)
            if robadas:
                print(f"Has robado {len(robadas)} carta(s).")
            if found:
                self.player.remove_card(found)
                self.carta_jugador = found
                self.add_to_historial(f"Jugador roba y RESPONDE con {found}")
                print(f"Has jugado {found}.")
            else:
                print("No encontraste ese palo. Te quedas la carta de la CPU.")
                self.player.add_card(self.carta_cpu)
                self.add_to_historial("Jugador se queda la carta de la CPU (no pudo responder).")

        self.turn_player = True

    def cpu_responde(self):
        """La CPU responde a self.carta_jugador. Muestra su carta de inmediato."""
        print("")  
        palo_salida = self.carta_jugador.palo
        if self.cpu.has_palo(palo_salida):
            carta_resp = self.cpu.choose_card_to_play(
                palo_salida=palo_salida,
                carta_oponente=self.carta_jugador,
                mano_oponente=self.player.hand
            )
            if carta_resp:
                self.cpu.remove_card(carta_resp)
                self.carta_cpu = carta_resp
                print(f"[La CPU RESPONDE con {carta_resp}]")
                self.add_to_historial(f"CPU RESPONDE con {carta_resp}")
            else:
                print("CPU dice: no pudo responder (raro).")
                self.add_to_historial("CPU no pudo responder ???")
        else:
            print("La CPU no tiene ese palo. Roba...")
            robadas, found = self.robar_hasta_encontrar_palo(self.cpu, palo_salida)
            if robadas:
                print(f"La CPU roba {len(robadas)} carta(s).")
            if found:
                self.cpu.remove_card(found)
                self.carta_cpu = found
                print(f"[La CPU RESPONDE con {found}]")
                self.add_to_historial(f"CPU roba y RESPONDE con {found}")
            else:
                print("CPU no encontró ese palo. Se queda la carta del Jugador.")
                self.cpu.add_card(self.carta_jugador)
                self.add_to_historial("CPU se queda la carta del Jugador (no pudo responder).")

        self.turn_player = False

    def comparar_ronda(self):
        """
        Si ambos palos coinciden, se comparan fuerzas. 
        Quien gana mantiene turn_player = True/False.
        """
        if not self.carta_jugador or not self.carta_cpu:
            return

        if self.carta_jugador.palo == self.carta_cpu.palo:
            f_jug = self.carta_jugador.valor_carta()
            f_cpu = self.carta_cpu.valor_carta()
            if f_jug > f_cpu:
                self.add_to_historial("=> Jugador GANA la ronda (carta más fuerte).")
                print("\n[El Jugador GANA la ronda]")
                self.turn_player = True
            elif f_jug < f_cpu:
                self.add_to_historial("=> CPU GANA la ronda (carta más fuerte).")
                print("\n[La CPU GANA la ronda]")
                self.turn_player = False
            else:
                self.add_to_historial("=> Empate improbable => Jugador.")
                print("\n[Empate improbable => Jugador]")
                self.turn_player = True
        else:
            self.add_to_historial("=> Palos distintos, sin comparación.")
            print("\n[No coinciden palos => sin comparación]")

    def limpiar_ronda(self):
        self.carta_jugador = None
        self.carta_cpu = None

    # ---------------- MENU PRINCIPAL ----------------

    def main_menu(self):
        inicia_jugador = True
        while True:
            limpiar_pantalla()
            print("========================================")
            print("    BIENVENIDO AL JUEGO DE CARTAS (OOP) ")
            print("========================================")
            print(f"Victorias: {self.victorias} | Derrotas: {self.derrotas} | Empates: {self.empates}\n")
            print("0) Instrucciones")
            print("1) Modo FÁCIL")
            print("2) Modo NORMAL")
            print("3) Modo ABUELO (Trampas)")
            print("4) Salir")
            opcion = input("Elige una opción: ")

            if opcion == '0':
                limpiar_pantalla()
                self.imprimir_instrucciones()
                input("\n[ENTER para volver al menú]")
                continue
            elif opcion == '1':
                modo = "facil"
            elif opcion == '2':
                modo = "normal"
            elif opcion == '3':
                modo = "abuelo"
            elif opcion == '4':
                print("¡Gracias por jugar!")
                sys.exit(0)
            else:
                print("Opción inválida.")
                input("[ENTER] para continuar.")
                continue

            while True:
                resultado = self.run_partida(modo=modo, inicia_jugador=inicia_jugador)
                if resultado == "Empate":
                    pass
                elif resultado == "Jugador":
                    inicia_jugador = True
                elif resultado == "CPU":
                    inicia_jugador = False

                resp = input("\n¿Jugar otra partida en el MISMO modo? (s/n): ")
                if resp.lower() != 's':
                    break


# ===============================================================
# EJECUCIÓN
# ===============================================================

if __name__ == "__main__":
    game = Game()
    game.main_menu()
