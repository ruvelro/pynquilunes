from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass, field
from math import comb
from typing import Optional

from .models import ORDEN_CO, ORDEN_EB, PALOS_CO, PALOS_EB, Card, CpuMode, Winner, normalize_mode


@dataclass
class TrickSummary:
    leader: str
    responder: str
    player_card: Optional[Card]
    cpu_card: Optional[Card]
    winner: str
    note: str
    # True si quien respondía no pudo seguir el palo y se llevó la carta de salida.
    lead_taken: bool = False


@dataclass
class GameState:
    player_hand: list[Card] = field(default_factory=list)
    cpu_hand: list[Card] = field(default_factory=list)
    deck: list[Card] = field(default_factory=list)
    discard: list[Card] = field(default_factory=list)
    turn_player: bool = True
    table_player: Optional[Card] = None
    table_cpu: Optional[Card] = None
    trick_leader_player: Optional[bool] = None
    # Quien respondía no pudo seguir el palo y se llevó la carta de salida a la mano:
    # la mesa queda vacía y `taken_card` recuerda cuál era hasta `clear_table()`.
    lead_taken: bool = False
    taken_card: Optional[Card] = None
    trick_resolved: bool = False
    history: list[str] = field(default_factory=list)
    victories: int = 0
    defeats: int = 0
    draws: int = 0
    match_result: Optional[Winner] = None


class GameEngine:
    """Reglas y estado de Quinquis. No hace entrada/salida: las interfaces lo dirigen.

    Ciclo de una baza:
      1. `lead_by_player(i)` o `lead_by_cpu()`.
      2. Responde el otro: `respond_by_cpu()`, o bien el jugador con
         `respond_by_player(i)`; si no tiene el palo, `draw_one_for_player_response()`
         hasta que le salga y, si el mazo se agota, `player_cannot_respond_take_lead()`.
      3. `resolve_trick()`, `clear_table()` y `check_match_end()`.
    """

    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()
        self.state = GameState()
        self.cpu_mode: CpuMode = "normal"
        # Quién abre la siguiente partida: el ganador de la anterior (en empate no cambia).
        self.player_starts_next = True

    # ------------------------------------------------------------------ partida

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

    def new_match(self, mode: CpuMode = "normal", player_starts: Optional[bool] = None) -> None:
        """Empieza una partida. Con `player_starts=None` sale el ganador de la anterior."""
        st = self.state
        st.player_hand.clear()
        st.cpu_hand.clear()
        st.discard.clear()
        st.history.clear()
        self.clear_table()
        st.turn_player = self.player_starts_next if player_starts is None else player_starts
        st.match_result = None
        self.cpu_mode = normalize_mode(mode)

        st.deck = self.build_deck()
        self.rng.shuffle(st.deck)
        for _ in range(4):
            st.player_hand.append(st.deck.pop())
            st.cpu_hand.append(st.deck.pop())

    def trick_in_progress(self) -> bool:
        st = self.state
        return st.table_player is not None or st.table_cpu is not None or st.lead_taken

    def check_match_end(self) -> Optional[Winner]:
        """Devuelve el resultado si la partida ha terminado. Solo se decide entre bazas."""
        st = self.state
        if st.match_result is not None:
            return st.match_result
        if self.trick_in_progress():
            return None

        pj = len(st.player_hand)
        pc = len(st.cpu_hand)
        if pj == 0 and pc == 0:
            st.draws += 1
            st.match_result = "Empate"
        elif pj == 0:
            st.victories += 1
            st.match_result = "Jugador"
            self.player_starts_next = True
        elif pc == 0:
            st.defeats += 1
            st.match_result = "CPU"
            self.player_starts_next = False
        return st.match_result

    # ------------------------------------------------------------ utilidades IA

    def _has_suit(self, hand: list[Card], suit: str) -> bool:
        return any(c.palo == suit for c in hand)

    def _strongest(self, cards: list[Card]) -> Card:
        return max(cards, key=lambda c: c.strength())

    def _weakest(self, cards: list[Card]) -> Card:
        return min(cards, key=lambda c: c.strength())

    def _lowest_winning(self, cards: list[Card], target: Card) -> Optional[Card]:
        winning = [c for c in cards if c.strength() > target.strength()]
        if not winning:
            return None
        return self._weakest(winning)

    @staticmethod
    def _by_suit(cards: list[Card]) -> dict[str, list[Card]]:
        out: dict[str, list[Card]] = {}
        for c in cards:
            out.setdefault(c.palo, []).append(c)
        return out

    # ------------------------------------------------------------- modo abuelo
    #
    # El abuelo hace trampa: ve la mano del jugador y lleva la cuenta de qué cartas
    # quedan en el mazo (no su orden). Su plan es salir por palos que el jugador no
    # tiene para obligarle a robar, y conservar la salida siempre que pueda. Cuando
    # el mazo se agota ya no hay azar y calcula la partida con una búsqueda minimax.

    def _abuelo_lead_score(self, card: Card, player_by_suit: dict[str, list[Card]]) -> float:
        deck = self.state.deck
        in_player = player_by_suit.get(card.palo, [])
        keep = -0.05 * card.strength()  # a igualdad, gasta la carta más floja

        if not in_player:
            in_deck = [c for c in deck if c.palo == card.palo]
            if not in_deck:
                # Roba el mazo entero sin encontrar el palo y además se lleva la carta.
                return 100.0 + len(deck)
            expected_draws = (len(deck) + 1) / (len(in_deck) + 1)
            p_keep_lead = sum(1 for c in in_deck if c.strength() < card.strength()) / len(in_deck)
            # Aquí sí interesa la carta fuerte: con ella se conserva la salida.
            return 10.0 + 2.0 * expected_draws + 4.0 * p_keep_lead

        if all(c.strength() < card.strength() for c in in_player):
            # No puede ganarla: el abuelo conserva la salida. Mejor si le deja sin palo.
            return 5.0 + (3.0 if len(in_player) == 1 else 0.0) + keep
        # Perderá la salida: que sea con la carta que menos vale.
        return -2.0 + keep

    def _choose_abuelo_lead(self) -> Card:
        st = self.state
        if not st.deck:
            best = self._search_best_move(st.cpu_hand, st.player_hand, lead=None)
            if best is not None:
                return best
        player_by_suit = self._by_suit(st.player_hand)
        if len(st.cpu_hand) == 2:
            # Con dos cartas, una salida que no se puede perder es victoria segura.
            for card in st.cpu_hand:
                in_player = player_by_suit.get(card.palo, [])
                if in_player and all(c.strength() < card.strength() for c in in_player):
                    return card
        return max(st.cpu_hand, key=lambda c: self._abuelo_lead_score(c, player_by_suit))

    def _choose_abuelo_response(self, same_suit: list[Card], opponent_card: Card) -> Card:
        st = self.state
        if not st.deck:
            best = self._search_best_move(st.cpu_hand, st.player_hand, lead=opponent_card)
            if best is not None:
                return best
        best = self._lowest_winning(same_suit, opponent_card)
        return best if best is not None else self._weakest(same_suit)

    @staticmethod
    def _search_best_move(mine: Iterable[Card], theirs: Iterable[Card], lead: Optional[Card]) -> Optional[Card]:
        """Minimax con mazo vacío: mejor carta de `mine` contra la mano `theirs`.

        `lead` es la carta con la que ha salido el rival si toca responder (ya fuera de
        su mano). Dentro, "cpu" es quien decide y "player" su rival.
        """
        cpu = frozenset(mine)
        player = frozenset(theirs)
        total = len(cpu) + len(player)
        depth = 12 if total <= 8 else 5 if total <= 12 else 3 if total <= 18 else 2
        memo: dict[tuple[frozenset[Card], frozenset[Card], bool, int], float] = {}

        def evaluate(c: frozenset[Card], p: frozenset[Card]) -> Optional[float]:
            if not c and not p:
                return 0.0
            if not p:
                return -1.0
            if not c:
                return 1.0
            return None

        def after_trick(c: frozenset[Card], p: frozenset[Card], cpu_leads: bool, d: int) -> float:
            end = evaluate(c, p)
            if end is not None:
                return end
            if d <= 0:
                return max(-0.9, min(0.9, (len(p) - len(c)) / 10.0))
            key = (c, p, cpu_leads, d)
            if key not in memo:
                memo[key] = lead_value(c, p, cpu_leads, d)
            return memo[key]

        def response_values(
            c: frozenset[Card], p: frozenset[Card], cpu_leads: bool, card: Card, d: int
        ) -> list[tuple[Optional[Card], float]]:
            """Valor (para la CPU) de cada respuesta posible a `card`."""
            if cpu_leads:
                c2 = c - {card}
                answers = [r for r in p if r.palo == card.palo]
                if not answers:
                    return [(None, after_trick(c2, p | {card}, True, d - 1))]
                return [
                    (r, after_trick(c2, p - {r}, card.strength() > r.strength(), d - 1))
                    for r in answers
                ]
            p2 = p - {card}
            answers = [r for r in c if r.palo == card.palo]
            if not answers:
                return [(None, after_trick(c | {card}, p2, False, d - 1))]
            return [
                (r, after_trick(c - {r}, p2, r.strength() > card.strength(), d - 1))
                for r in answers
            ]

        def lead_value(c: frozenset[Card], p: frozenset[Card], cpu_leads: bool, d: int) -> float:
            if cpu_leads:
                return max(min(v for _, v in response_values(c, p, True, card, d)) for card in c)
            return min(max(v for _, v in response_values(c, p, False, card, d)) for card in p)

        def tie_break(card: Card) -> int:
            return -card.strength()

        if lead is None:
            scored = [
                (min(v for _, v in response_values(cpu, player, True, card, depth)), tie_break(card), card)
                for card in cpu
            ]
        else:
            # La carta del jugador ya está en la mesa, fuera de su mano.
            scored = [
                (v, tie_break(r), r)
                for r, v in response_values(cpu, player | {lead}, False, lead, depth)
                if r is not None
            ]
        if not scored:
            return None
        return max(scored, key=lambda item: (item[0], item[1]))[2]

    # ----------------------------------------------------------- decisiones CPU

    def _counted_endgame_move(self, lead: Optional[Card]) -> Optional[Card]:
        """Con el mazo agotado, la CPU sabe por descarte qué cartas tiene el jugador y calcula el final."""
        st = self.state
        if st.deck or self.cpu_mode == "defensivo":
            return None
        return self._search_best_move(st.cpu_hand, self._unseen_from(st.cpu_hand), lead=lead)

    def _choose_cpu_lead(self) -> Card:
        st = self.state
        hand = st.cpu_hand
        if self.cpu_mode == "abuelo":
            return self._choose_abuelo_lead()
        if self.cpu_mode == "defensivo":
            return self._weakest(hand)
        best = self._counted_endgame_move(None)
        if best is not None:
            return best
        if self.cpu_mode == "agresivo":
            # Cuenta las cartas que han salido y sale por donde más daño espera hacer.
            unseen = self._unseen_from(hand)
            return max(hand, key=lambda c: self._counted_lead_score(c, unseen, len(st.player_hand), len(st.deck)))
        # Normal. En modo `ia` solo se llega aquí si la IA no ha elegido carta: juega como Normal.
        return self._strongest(hand)

    def _choose_cpu_response(self, suit: str, opponent_card: Card) -> Optional[Card]:
        same_suit = [c for c in self.state.cpu_hand if c.palo == suit]
        if not same_suit:
            return None
        if self.cpu_mode == "abuelo":
            return self._choose_abuelo_response(same_suit, opponent_card)
        best = self._counted_endgame_move(opponent_card)
        if best is not None:
            return best
        if self.cpu_mode == "agresivo":
            winning = [c for c in same_suit if c.strength() > opponent_card.strength()]
            if winning:
                return self._strongest(winning)
            return self._weakest(same_suit)
        # Defensivo y normal: gana con lo justo; si no puede, suelta la peor del palo.
        best = self._lowest_winning(same_suit, opponent_card)
        return best if best is not None else self._weakest(same_suit)

    # ------------------------------------------------------------------- salida

    def _require_no_trick(self) -> None:
        if self.state.match_result is not None:
            raise ValueError("La partida ya ha terminado.")
        if self.trick_in_progress():
            raise ValueError("Ya hay una baza en curso.")

    def lead_by_player(self, hand_index: int) -> Card:
        st = self.state
        self._require_no_trick()
        if not st.turn_player:
            raise ValueError("No es el turno del jugador para salir.")
        if not 0 <= hand_index < len(st.player_hand):
            raise ValueError("Índice de carta inválido.")

        card = st.player_hand.pop(hand_index)
        st.table_player = card
        st.trick_leader_player = True
        st.turn_player = False
        st.history.append(f"Jugador sale con {card}.")
        return card

    def cpu_legal_moves(self) -> list[int]:
        """Índices de `cpu_hand` que la CPU puede elegir ahora mismo.

        Vacío si no le toca decidir: no es su turno o, al responder, no tiene el palo
        (entonces roba sola hasta encontrarlo y no hay nada que elegir).
        """
        st = self.state
        if st.match_result is not None or st.lead_taken or st.trick_resolved:
            return []
        if not self.trick_in_progress() and not st.turn_player:
            return list(range(len(st.cpu_hand)))
        if st.table_player is not None and st.table_cpu is None:
            suit = st.table_player.palo
            return [i for i, c in enumerate(st.cpu_hand) if c.palo == suit]
        return []

    def lead_by_cpu(self, hand_index: Optional[int] = None) -> Card:
        """Sale la CPU. Con `hand_index` juega esa carta (decisión de una IA externa)."""
        st = self.state
        self._require_no_trick()
        if st.turn_player:
            raise ValueError("No es el turno de la CPU para salir.")
        if not st.cpu_hand:
            raise ValueError("La CPU no tiene cartas para salir.")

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

    # ------------------------------------------------------ respuesta del jugador

    def _require_player_response_phase(self) -> Card:
        st = self.state
        if st.table_cpu is None or st.table_player is not None or st.lead_taken or st.trick_resolved:
            raise ValueError("El jugador no está en fase de respuesta.")
        return st.table_cpu

    def player_response_pending(self) -> bool:
        st = self.state
        return (
            st.table_cpu is not None
            and st.table_player is None
            and not st.lead_taken
            and not st.trick_resolved
        )

    def player_must_draw_for_response(self) -> bool:
        """True si al jugador le toca responder y no tiene el palo de salida."""
        st = self.state
        if not self.player_response_pending():
            return False
        return not self._has_suit(st.player_hand, st.table_cpu.palo)  # type: ignore[union-attr]

    def player_can_draw_for_response(self) -> bool:
        return self.player_must_draw_for_response() and bool(self.state.deck)

    def player_must_take_lead(self) -> bool:
        """True si no tiene el palo, el mazo está vacío y solo le queda llevarse la carta."""
        return self.player_must_draw_for_response() and not self.state.deck

    def respond_by_player(self, hand_index: int) -> Card:
        st = self.state
        lead = self._require_player_response_phase()
        suit = lead.palo
        if not self._has_suit(st.player_hand, suit):
            raise ValueError(f"No tienes palo {suit}: debes robar del mazo.")
        if not 0 <= hand_index < len(st.player_hand):
            raise ValueError("Debes elegir una carta válida para responder.")
        card = st.player_hand[hand_index]
        if card.palo != suit:
            raise ValueError(f"Debes responder con palo {suit}.")
        st.player_hand.pop(hand_index)
        st.table_player = card
        st.history.append(f"Jugador responde con {card}.")
        return card

    def draw_one_for_player_response(self) -> Card:
        st = self.state
        lead = self._require_player_response_phase()
        suit = lead.palo
        if self._has_suit(st.player_hand, suit):
            raise ValueError(f"Ya tienes palo {suit}; debes responder jugando una carta.")
        if not st.deck:
            raise ValueError("No quedan cartas en el mazo para robar.")

        card = st.deck.pop()
        st.player_hand.append(card)
        st.history.append(f"Jugador roba {card}.")
        return card

    def player_cannot_respond_take_lead(self) -> Card:
        st = self.state
        lead = self._require_player_response_phase()
        suit = lead.palo
        if self._has_suit(st.player_hand, suit):
            raise ValueError(f"Aún puedes responder con palo {suit}.")
        if st.deck:
            raise ValueError("Aún debes robar cartas del mazo para intentar responder.")

        st.player_hand.append(lead)
        st.table_cpu = None
        st.taken_card = lead
        st.lead_taken = True
        st.history.append("Jugador no pudo responder y toma la carta de la CPU.")
        return lead

    def _unseen_from(self, hand: list[Card]) -> list[Card]:
        """Cartas que no ha visto el dueño de `hand`: están en el mazo o en la mano del rival."""
        st = self.state
        seen = {*hand, *st.discard, st.table_player, st.table_cpu}
        return [c for c in self.build_deck() if c not in seen]

    def _counted_lead_score(self, card: Card, unseen: list[Card], cpu_cards: int, deck_cards: int) -> float:
        """Lo que promete salir con `card` contando cartas, sin saber cuáles tiene la CPU."""
        total = len(unseen)
        same = [c for c in unseen if c.palo == card.palo]
        higher = sum(1 for c in same if c.strength() > card.strength())
        hands = comb(total, cpu_cards)
        p_void = comb(total - len(same), cpu_cards) / hands
        p_cannot_beat = comb(total - higher, cpu_cards) / hands
        p_win = p_cannot_beat - p_void
        p_lose = 1.0 - p_cannot_beat

        if not same:
            void_value = 100.0 + deck_cards  # roba todo el mazo y además se lleva la carta
        else:
            expected_draws = (deck_cards + 1) / (len(same) + 1)
            void_value = 10.0 + 2.0 * expected_draws + 4.0 * (1 - higher / len(same))
        keep = -0.05 * card.strength()  # a igualdad, gasta la carta más floja
        return p_void * void_value + p_win * 5.0 - p_lose * 2.0 + keep

    def suggest_player_move(self) -> Optional[int]:
        """Índice de la carta recomendada. None si no toca jugar carta.

        No mira la mano de la CPU: cuenta las cartas que ya han salido, como haría un buen
        jugador. Con el mazo agotado eso basta para saber qué cartas le quedan a la CPU.
        """
        st = self.state
        hand = st.player_hand
        if not hand or st.match_result is not None:
            return None
        unseen = self._unseen_from(hand)
        if self.player_response_pending():
            lead = st.table_cpu
            assert lead is not None
            same_suit = [c for c in hand if c.palo == lead.palo]
            if not same_suit:
                return None
            best = None if st.deck else self._search_best_move(hand, unseen, lead=lead)
            if best is None:
                best = self._lowest_winning(same_suit, lead) or self._weakest(same_suit)
            return hand.index(best)
        if not self.trick_in_progress() and st.turn_player:
            best = None if st.deck else self._search_best_move(hand, unseen, lead=None)
            if best is None:
                cpu_cards, deck_cards = len(st.cpu_hand), len(st.deck)
                best = max(hand, key=lambda c: self._counted_lead_score(c, unseen, cpu_cards, deck_cards))
            return hand.index(best)
        return None

    # ------------------------------------------------------- respuesta de la CPU

    def respond_by_cpu(self, hand_index: Optional[int] = None) -> tuple[list[Card], Optional[Card], bool]:
        """La CPU responde. Devuelve (cartas robadas, carta jugada, si pudo responder).

        Con `hand_index` juega esa carta (decisión de una IA externa); debe ser del palo
        de salida. Si la CPU no tiene el palo, el robo es obligatorio y se ignora.
        """
        st = self.state
        if st.table_player is None or st.table_cpu is not None or st.lead_taken or st.trick_resolved:
            raise ValueError("La CPU no está en fase de respuesta.")

        lead = st.table_player
        suit = lead.palo
        if hand_index is not None and self._has_suit(st.cpu_hand, suit):
            if not 0 <= hand_index < len(st.cpu_hand):
                raise ValueError("Índice de carta de la CPU inválido.")
            card = st.cpu_hand[hand_index]
            if card.palo != suit:
                raise ValueError(f"La CPU debe responder con palo {suit}.")
            st.cpu_hand.remove(card)
            st.table_cpu = card
            st.history.append(f"CPU responde con {card}.")
            return [], card, True
        drawn: list[Card] = []
        while not self._has_suit(st.cpu_hand, suit) and st.deck:
            card = st.deck.pop()
            st.cpu_hand.append(card)
            drawn.append(card)

        if not self._has_suit(st.cpu_hand, suit):
            st.cpu_hand.append(lead)
            st.table_player = None
            st.taken_card = lead
            st.lead_taken = True
            if drawn:
                st.history.append(f"CPU roba {len(drawn)} carta(s) sin encontrar {suit}.")
            st.history.append("CPU no pudo responder y toma la carta del jugador.")
            return drawn, None, False

        chosen = self._choose_cpu_response(suit, lead)
        assert chosen is not None
        st.cpu_hand.remove(chosen)
        st.table_cpu = chosen
        if drawn:
            st.history.append(f"CPU roba {len(drawn)} carta(s) y responde con {chosen}.")
        else:
            st.history.append(f"CPU responde con {chosen}.")
        return drawn, chosen, True

    # ------------------------------------------------------------------ cierre

    def resolve_trick(self) -> TrickSummary:
        st = self.state
        if not self.trick_in_progress():
            raise ValueError("No hay baza activa para resolver.")
        if st.trick_resolved:
            raise ValueError("La baza ya está resuelta.")
        if st.trick_leader_player is None:
            raise ValueError("No hay información del líder de la baza.")

        player_card = st.table_player
        cpu_card = st.table_cpu
        leader = "Jugador" if st.trick_leader_player else "CPU"
        responder = "CPU" if st.trick_leader_player else "Jugador"

        if player_card is not None and cpu_card is not None:
            # El motor obliga a seguir el palo, así que siempre se comparan cartas del mismo palo.
            winner = "Jugador" if player_card.strength() > cpu_card.strength() else "CPU"
            note = f"Gana la baza {'el Jugador' if winner == 'Jugador' else 'la CPU'}."
            st.discard.extend([player_card, cpu_card])
        elif st.lead_taken:
            # La carta ya está en la mano de quien se la llevó; el resumen la sigue mostrando.
            if st.trick_leader_player:
                player_card = st.taken_card
            else:
                cpu_card = st.taken_card
            winner = leader
            note = f"{responder} no pudo responder: {leader} conserva la salida."
        else:
            raise ValueError("Falta la respuesta a la carta de salida.")

        st.turn_player = winner == "Jugador"
        st.trick_resolved = True
        st.history.append(f"Resultado de baza: {note}")
        return TrickSummary(
            leader=leader,
            responder=responder,
            player_card=player_card,
            cpu_card=cpu_card,
            winner=winner,
            note=note,
            lead_taken=st.lead_taken,
        )

    def clear_table(self) -> None:
        st = self.state
        st.table_player = None
        st.table_cpu = None
        st.trick_leader_player = None
        st.lead_taken = False
        st.taken_card = None
        st.trick_resolved = False
