from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from .models import Card, CpuMode, ORDEN_CO, ORDEN_EB, PALOS_CO, PALOS_EB, Winner


@dataclass
class TrickSummary:
    leader: str
    responder: str
    player_card: Optional[Card]
    cpu_card: Optional[Card]
    winner: Optional[str]
    note: str


@dataclass
class GameState:
    player_hand: list[Card] = field(default_factory=list)
    cpu_hand: list[Card] = field(default_factory=list)
    deck: list[Card] = field(default_factory=list)
    turn_player: bool = True
    table_player: Optional[Card] = None
    table_cpu: Optional[Card] = None
    trick_leader_player: Optional[bool] = None
    history: list[str] = field(default_factory=list)
    victories: int = 0
    defeats: int = 0
    draws: int = 0
    match_result: Optional[Winner] = None


class GameEngine:
    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()
        self.state = GameState()
        self.cpu_mode: CpuMode = "normal"

    @staticmethod
    def build_deck() -> list[Card]:
        deck: list[Card] = []
        for palo in PALOS_EB:
            for valor in ORDEN_EB:
                deck.append(Card(valor, palo))
        for palo in PALOS_CO:
            for valor in ORDEN_CO:
                deck.append(Card(valor, palo))
        return deck

    def new_match(self, mode: CpuMode = "facil", player_starts: bool = True) -> None:
        st = self.state
        st.player_hand.clear()
        st.cpu_hand.clear()
        st.history.clear()
        st.table_player = None
        st.table_cpu = None
        st.trick_leader_player = None
        st.turn_player = player_starts
        st.match_result = None
        self.cpu_mode = mode

        st.deck = self.build_deck()
        self.rng.shuffle(st.deck)
        for _ in range(4):
            st.player_hand.append(st.deck.pop())
            st.cpu_hand.append(st.deck.pop())

    def check_match_end(self) -> Optional[Winner]:
        st = self.state
        if st.match_result is not None:
            return st.match_result

        pj = len(st.player_hand)
        pc = len(st.cpu_hand)
        if pj == 0 and pc == 0:
            st.draws += 1
            st.match_result = "Empate"
            return st.match_result
        if pj == 0:
            st.victories += 1
            st.match_result = "Jugador"
            return st.match_result
        if pc == 0:
            st.defeats += 1
            st.match_result = "CPU"
            return st.match_result
        return None

    def _has_suit(self, hand: list[Card], suit: str) -> bool:
        return any(c.palo == suit for c in hand)

    def _draw_until_suit(self, hand: list[Card], suit: str) -> tuple[list[Card], Optional[Card]]:
        drawn: list[Card] = []
        while self.state.deck:
            card = self.state.deck.pop()
            hand.append(card)
            drawn.append(card)
            if card.palo == suit:
                return drawn, card
        return drawn, None

    def _strongest(self, cards: list[Card]) -> Card:
        return max(cards, key=lambda c: c.strength())

    def _weakest(self, cards: list[Card]) -> Card:
        return min(cards, key=lambda c: c.strength())

    def _lowest_winning(self, cards: list[Card], target: Card) -> Optional[Card]:
        winning = [c for c in cards if c.strength() > target.strength()]
        if not winning:
            return None
        return self._weakest(winning)

    def _hand_advantage(self, cpu_hand: list[Card], player_hand: list[Card]) -> float:
        cpu_beats = 0
        player_beats = 0
        for c_cpu in cpu_hand:
            for c_pl in player_hand:
                if c_cpu.palo != c_pl.palo:
                    continue
                if c_cpu.strength() > c_pl.strength():
                    cpu_beats += 1
                elif c_cpu.strength() < c_pl.strength():
                    player_beats += 1
        # Menos cartas es mejor para el objetivo final.
        count_bias = (len(player_hand) - len(cpu_hand)) * 2.0
        return float(cpu_beats - player_beats) + count_bias

    def _choose_abuelo_lead_for_hands(self, cpu_hand: list[Card], player_hand: list[Card]) -> Card:
        per_suit: dict[str, list[Card]] = {}
        for c in cpu_hand:
            per_suit.setdefault(c.palo, []).append(c)

        player_by_suit: dict[str, list[Card]] = {}
        for c in player_hand:
            player_by_suit.setdefault(c.palo, []).append(c)

        best_card = self._strongest(cpu_hand)
        best_score = -10_000.0
        for suit, cards in per_suit.items():
            lead = self._strongest(cards)
            opp_cards = player_by_suit.get(suit, [])
            beat_count = sum(1 for oc in opp_cards if lead.strength() > oc.strength())
            score = float(beat_count) - 0.10 * lead.strength()
            if score > best_score:
                best_score = score
                best_card = lead
        return best_card

    def _choose_player_response_for_sim(self, hand: list[Card], lead: Card) -> tuple[Optional[Card], bool]:
        same_suit = [c for c in hand if c.palo == lead.palo]
        if not same_suit:
            return None, False
        candidate = self._lowest_winning(same_suit, lead)
        if candidate is not None:
            return candidate, True
        return self._weakest(same_suit), True

    def _simulate_next_trick_score(
        self, cpu_hand: list[Card], player_hand: list[Card], cpu_starts: bool
    ) -> float:
        if not cpu_hand or not player_hand:
            return self._hand_advantage(cpu_hand, player_hand)

        cpu_sim = cpu_hand.copy()
        player_sim = player_hand.copy()

        if cpu_starts:
            lead = self._choose_abuelo_lead_for_hands(cpu_sim, player_sim)
            cpu_sim.remove(lead)
            player_resp, responded = self._choose_player_response_for_sim(player_sim, lead)
            if not responded:
                player_sim.append(lead)
                return 6.0 + self._hand_advantage(cpu_sim, player_sim)
            player_sim.remove(player_resp)  # type: ignore[arg-type]
            cpu_wins = lead.strength() > player_resp.strength()  # type: ignore[union-attr]
            trick_score = 4.0 if cpu_wins else -4.0
            return trick_score + self._hand_advantage(cpu_sim, player_sim)

        # Simulación cuando el jugador abriría la siguiente baza.
        player_lead = self._strongest(player_sim)
        player_sim.remove(player_lead)
        same_suit = [c for c in cpu_sim if c.palo == player_lead.palo]
        if not same_suit:
            cpu_sim.append(player_lead)
            return -6.0 + self._hand_advantage(cpu_sim, player_sim)
        cpu_resp = self._lowest_winning(same_suit, player_lead)
        if cpu_resp is None:
            cpu_resp = self._weakest(same_suit)
        cpu_sim.remove(cpu_resp)
        cpu_wins = cpu_resp.strength() > player_lead.strength()
        trick_score = 4.0 if cpu_wins else -4.0
        return trick_score + self._hand_advantage(cpu_sim, player_sim)

    def _choose_cpu_lead(self) -> Card:
        hand = self.state.cpu_hand
        if self.cpu_mode in ("facil", "defensivo"):
            return self._weakest(hand)
        if self.cpu_mode in ("normal", "ia"):
            return self._strongest(hand)
        if self.cpu_mode == "agresivo":
            return self._strongest(hand)
        # Modo abuelo: usa información de la mano del jugador.
        return self._choose_abuelo_lead_for_hands(hand, self.state.player_hand)

    def _choose_cpu_response(self, suit: str, opponent_card: Card) -> Optional[Card]:
        same_suit = [c for c in self.state.cpu_hand if c.palo == suit]
        if not same_suit:
            return None
        if self.cpu_mode in ("facil", "defensivo"):
            best = self._lowest_winning(same_suit, opponent_card)
            if best is not None:
                return best
            return self._weakest(same_suit)
        if self.cpu_mode in ("normal", "ia"):
            best = self._lowest_winning(same_suit, opponent_card)
            if best is not None:
                # Regla estratégica: descartar la peor carta que aún gana.
                return best
            # Si no puede ganar, descarta su peor carta del palo.
            return self._weakest(same_suit)
        if self.cpu_mode == "agresivo":
            winning = [c for c in same_suit if c.strength() > opponent_card.strength()]
            if winning:
                return self._strongest(winning)
            return self._weakest(same_suit)

        # Modo abuelo: evalúa la baza actual y la próxima baza con información completa.
        best_card = same_suit[0]
        best_score = -10_000.0
        for candidate in same_suit:
            cpu_after = self.state.cpu_hand.copy()
            cpu_after.remove(candidate)
            player_after = self.state.player_hand.copy()

            cpu_wins_now = candidate.strength() > opponent_card.strength()
            immediate = 12.0 if cpu_wins_now else -8.0
            keep_value = -0.15 * candidate.strength()
            future = self._simulate_next_trick_score(
                cpu_hand=cpu_after,
                player_hand=player_after,
                cpu_starts=cpu_wins_now,
            )
            score = immediate + keep_value + 1.25 * future
            if score > best_score:
                best_score = score
                best_card = candidate
        return best_card

    def lead_by_player(self, hand_index: int) -> Card:
        st = self.state
        if not st.turn_player:
            raise ValueError("No es el turno del jugador para salir.")
        if st.table_player or st.table_cpu:
            raise ValueError("Ya hay una baza en curso.")
        if not 0 <= hand_index < len(st.player_hand):
            raise ValueError("Índice de carta inválido.")

        card = st.player_hand.pop(hand_index)
        st.table_player = card
        st.trick_leader_player = True
        st.turn_player = False
        st.history.append(f"Jugador sale con {card}.")
        return card

    def cpu_legal_moves(self) -> list[int]:
        """Índices de `cpu_hand` que la CPU puede jugar ahora mismo.

        Devuelve lista vacía si la CPU no tiene que elegir carta (no es su turno o,
        al responder, no tiene el palo y el robo es automático).
        """
        st = self.state
        if st.table_player is None and st.table_cpu is None and not st.turn_player:
            return list(range(len(st.cpu_hand)))
        if st.table_player is not None and st.table_cpu is None:
            suit = st.table_player.palo
            return [i for i, c in enumerate(st.cpu_hand) if c.palo == suit]
        return []

    def lead_by_cpu(self, hand_index: Optional[int] = None) -> Card:
        """Sale la CPU. Con `hand_index` juega esa carta (decisión externa)."""
        st = self.state
        if st.turn_player:
            raise ValueError("No es el turno de la CPU para salir.")
        if st.table_player or st.table_cpu:
            raise ValueError("Ya hay una baza en curso.")

        if hand_index is not None:
            if not 0 <= hand_index < len(st.cpu_hand):
                raise ValueError("Índice de carta de la CPU inválido.")
            card = st.cpu_hand[hand_index]
        else:
            card = self._choose_cpu_lead()
        st.cpu_hand.remove(card)
        st.table_cpu = card
        st.trick_leader_player = False
        st.turn_player = True
        st.history.append(f"CPU sale con {card}.")
        return card

    def respond_by_player(self, hand_index: Optional[int] = None) -> tuple[list[Card], Optional[Card], bool]:
        st = self.state
        if not st.table_cpu or st.table_player:
            raise ValueError("El jugador no está en fase de respuesta.")

        suit = st.table_cpu.palo
        if self._has_suit(st.player_hand, suit):
            if hand_index is None or not 0 <= hand_index < len(st.player_hand):
                raise ValueError("Debes elegir una carta válida para responder.")
            card = st.player_hand[hand_index]
            if card.palo != suit:
                raise ValueError(f"Debes responder con palo {suit}.")
            st.player_hand.pop(hand_index)
            st.table_player = card
            st.history.append(f"Jugador responde con {card}.")
            return [], card, True

        drawn, found = self._draw_until_suit(st.player_hand, suit)
        if found is not None:
            st.player_hand.remove(found)
            st.table_player = found
            st.history.append(f"Jugador roba y responde con {found}.")
            return drawn, found, True

        # No pudo responder: se queda la carta líder de CPU.
        st.player_hand.append(st.table_cpu)
        st.history.append("Jugador no pudo responder y toma la carta de la CPU.")
        return drawn, None, False

    def player_must_draw_for_response(self) -> bool:
        st = self.state
        if not st.table_cpu or st.table_player:
            return False
        suit = st.table_cpu.palo
        return not self._has_suit(st.player_hand, suit)

    def player_can_draw_for_response(self) -> bool:
        return self.player_must_draw_for_response() and bool(self.state.deck)

    def draw_one_for_player_response(self) -> Card:
        st = self.state
        if not st.table_cpu or st.table_player:
            raise ValueError("El jugador no estÃ¡ en fase de respuesta.")
        suit = st.table_cpu.palo
        if self._has_suit(st.player_hand, suit):
            raise ValueError(f"Ya tienes palo {suit}; debes responder jugando una carta.")
        if not st.deck:
            raise ValueError("No quedan cartas en el mazo para robar.")

        card = st.deck.pop()
        st.player_hand.append(card)
        st.history.append(f"Jugador roba {card}.")
        return card

    def player_cannot_respond_take_lead(self) -> None:
        st = self.state
        if not st.table_cpu or st.table_player:
            raise ValueError("El jugador no estÃ¡ en fase de respuesta.")
        suit = st.table_cpu.palo
        if self._has_suit(st.player_hand, suit):
            raise ValueError(f"AÃºn puedes responder con palo {suit}.")
        if st.deck:
            raise ValueError("AÃºn debes robar cartas del mazo para intentar responder.")

        st.player_hand.append(st.table_cpu)
        st.history.append("Jugador no pudo responder y toma la carta de la CPU.")

    def respond_by_cpu(self, hand_index: Optional[int] = None) -> tuple[list[Card], Optional[Card], bool]:
        """Responde la CPU. Con `hand_index` usa esa carta (debe ser del palo de salida).

        Si la CPU no tiene el palo, `hand_index` se ignora: el robo es obligatorio.
        """
        st = self.state
        if not st.table_player or st.table_cpu:
            raise ValueError("La CPU no está en fase de respuesta.")

        suit = st.table_player.palo
        if self._has_suit(st.cpu_hand, suit):
            if hand_index is not None:
                if not 0 <= hand_index < len(st.cpu_hand):
                    raise ValueError("Índice de carta de la CPU inválido.")
                card = st.cpu_hand[hand_index]
                if card.palo != suit:
                    raise ValueError(f"La CPU debe responder con palo {suit}.")
            else:
                card = self._choose_cpu_response(suit, st.table_player)
            if card is None:
                raise RuntimeError("Estado inválido al elegir respuesta CPU.")
            st.cpu_hand.remove(card)
            st.table_cpu = card
            st.history.append(f"CPU responde con {card}.")
            return [], card, True

        drawn, found = self._draw_until_suit(st.cpu_hand, suit)
        if found is not None:
            st.cpu_hand.remove(found)
            st.table_cpu = found
            st.history.append(f"CPU roba y responde con {found}.")
            return drawn, found, True

        # No pudo responder: se queda la carta líder del jugador.
        st.cpu_hand.append(st.table_player)
        st.history.append("CPU no pudo responder y toma la carta del jugador.")
        return drawn, None, False

    def resolve_trick(self) -> TrickSummary:
        st = self.state
        player_card = st.table_player
        cpu_card = st.table_cpu
        if not player_card and not cpu_card:
            raise ValueError("No hay baza activa para resolver.")

        if st.trick_leader_player is None:
            raise ValueError("No hay información del líder de la baza.")
        leader = "Jugador" if st.trick_leader_player else "CPU"

        responder = "CPU" if leader == "Jugador" else "Jugador"
        winner: Optional[str] = None
        note: str

        if player_card is not None and cpu_card is not None:
            if player_card.palo == cpu_card.palo:
                if player_card.strength() > cpu_card.strength():
                    winner = "Jugador"
                    st.turn_player = True
                    note = "Mismo palo: gana Jugador."
                elif player_card.strength() < cpu_card.strength():
                    winner = "CPU"
                    st.turn_player = False
                    note = "Mismo palo: gana CPU."
                else:
                    # No debería ocurrir con baraja sin duplicados del mismo palo+valor.
                    winner = "Jugador"
                    st.turn_player = True
                    note = "Empate técnico: prioridad al Jugador."
            else:
                # Palo distinto: se mantiene iniciativa del que salió.
                winner = leader
                st.turn_player = leader == "Jugador"
                note = "Palos distintos: conserva salida quien abrió."
        else:
            # Si alguien no pudo responder, quien salió conserva iniciativa.
            winner = leader
            st.turn_player = leader == "Jugador"
            note = "No hubo respuesta válida: conserva salida quien abrió."

        st.history.append(f"Resultado de baza: {note}")
        summary = TrickSummary(
            leader=leader,
            responder=responder,
            player_card=player_card,
            cpu_card=cpu_card,
            winner=winner,
            note=note,
        )
        return summary

    def clear_table(self) -> None:
        self.state.table_player = None
        self.state.table_cpu = None
        self.state.trick_leader_player = None


