import random

import pytest

from quinquis.engine import GameEngine
from quinquis.models import CPU_MODES, Card, normalize_mode


def make_engine(mode="normal", *, player=(), cpu=(), deck=(), player_turn=True) -> GameEngine:
    engine = GameEngine(rng=random.Random(1))
    engine.new_match(mode=mode, player_starts=player_turn)
    st = engine.state
    st.player_hand = list(player)
    st.cpu_hand = list(cpu)
    st.deck = list(deck)
    return engine


def lead_as_player(engine: GameEngine, card: Card) -> None:
    engine.state.player_hand.append(card)
    engine.lead_by_player(len(engine.state.player_hand) - 1)


# ---------------------------------------------------------------- preparación


def test_new_match_deals_four_cards_each_from_forty() -> None:
    engine = GameEngine(rng=random.Random(7))
    engine.new_match()
    st = engine.state
    cards = st.player_hand + st.cpu_hand + st.deck
    assert (len(st.player_hand), len(st.cpu_hand), len(st.deck)) == (4, 4, 32)
    assert len(set(cards)) == 40


def test_facil_is_an_alias_of_defensivo() -> None:
    engine = GameEngine()
    engine.new_match(mode="facil")
    assert engine.cpu_mode == "defensivo"
    assert normalize_mode("abuelo") == "abuelo"
    with pytest.raises(ValueError):
        normalize_mode("imposible")


def test_card_strength_order_is_inverted_for_copas_and_oros() -> None:
    assert Card("Rey", "Espadas").strength() > Card("As", "Espadas").strength()
    assert Card("As", "Oros").strength() > Card("Rey", "Oros").strength()


# ------------------------------------------------------------ respuesta de CPU


def test_cpu_discards_lowest_same_suit_when_cannot_win() -> None:
    engine = make_engine(cpu=[Card("3", "Copas"), Card("Caballo", "Copas")])
    lead_as_player(engine, Card("As", "Copas"))
    _, card, responded = engine.respond_by_cpu()
    assert responded is True
    assert card == Card("Caballo", "Copas")


def test_cpu_plays_lowest_winning_card_when_possible() -> None:
    engine = make_engine(cpu=[Card("As", "Copas"), Card("Sota", "Copas")])
    lead_as_player(engine, Card("Caballo", "Copas"))
    _, card, responded = engine.respond_by_cpu()
    assert responded is True
    assert card == Card("Sota", "Copas")


def test_aggressive_mode_uses_highest_winning_response() -> None:
    engine = make_engine(
        "agresivo", cpu=[Card("Sota", "Copas"), Card("As", "Copas"), Card("3", "Copas")], deck=[Card("4", "Oros")]
    )
    lead_as_player(engine, Card("Caballo", "Copas"))
    _, card, _ = engine.respond_by_cpu()
    assert card == Card("As", "Copas")


def test_cpu_draws_until_suit_plays_it_and_keeps_other_drawn_cards() -> None:
    engine = make_engine(
        cpu=[Card("Rey", "Bastos")],
        # Se roba con pop(): Espadas, Bastos, Oros, Oros y por fin As de Copas.
        deck=[Card("As", "Copas"), Card("4", "Oros"), Card("6", "Oros"), Card("4", "Bastos"), Card("As", "Espadas")],
    )
    lead_as_player(engine, Card("2", "Copas"))
    drawn, played, responded = engine.respond_by_cpu()

    assert responded is True
    assert played == Card("As", "Copas")
    assert len(drawn) == 5
    assert engine.state.cpu_hand == [
        Card("Rey", "Bastos"),
        Card("As", "Espadas"),
        Card("4", "Bastos"),
        Card("6", "Oros"),
        Card("4", "Oros"),
    ]
    assert engine.resolve_trick().winner == "CPU"


def test_leader_keeps_turn_if_cpu_cannot_respond() -> None:
    engine = make_engine(player=[Card("7", "Espadas"), Card("2", "Oros")], cpu=[Card("As", "Copas")])
    engine.lead_by_player(0)
    _, card, responded = engine.respond_by_cpu()

    assert (card, responded) == (None, False)
    assert Card("7", "Espadas") in engine.state.cpu_hand
    summary = engine.resolve_trick()
    assert summary.winner == "Jugador" and summary.lead_taken is True
    assert engine.state.turn_player is True
    assert engine.state.discard == []


# ---------------------------------------------------------------- salida de CPU


def test_defensive_mode_leads_with_weakest_card() -> None:
    engine = make_engine(
        "defensivo", cpu=[Card("As", "Copas"), Card("Rey", "Copas"), Card("7", "Espadas")], player_turn=False
    )
    assert engine.lead_by_cpu() == Card("Rey", "Copas")


def test_normal_mode_leads_with_strongest_card() -> None:
    engine = make_engine(
        "normal",
        cpu=[Card("2", "Copas"), Card("Rey", "Copas"), Card("7", "Espadas")],
        deck=[Card("4", "Oros")],
        player_turn=False,
    )
    assert engine.lead_by_cpu() == Card("2", "Copas")


def others_of_suit(suit: str, *kept: str) -> list[Card]:
    return [c for c in GameEngine.build_deck() if c.palo == suit and c.valor not in kept]


def test_aggressive_mode_counts_cards_and_leads_a_suit_nobody_else_can_have() -> None:
    # Todos los demás Bastos están en el descarte: el jugador no puede tenerlos, así que
    # tendrá que robar el mazo entero y llevarse la carta. La CPU no ve su mano: lo deduce.
    engine = make_engine(
        "agresivo",
        cpu=[Card("Rey", "Espadas"), Card("3", "Bastos")],
        player=[Card("4", "Oros"), Card("6", "Copas")],
        deck=[Card("5", "Oros"), Card("2", "Copas")],
        player_turn=False,
    )
    engine.state.discard = others_of_suit("Bastos", "3")
    assert engine.lead_by_cpu() == Card("3", "Bastos")


@pytest.mark.parametrize("mode", ["normal", "agresivo"])
def test_normal_and_aggressive_calculate_the_endgame_without_seeing_the_hand(mode: str) -> None:
    # Mazo vacío y el resto de la baraja en el descarte: contando se sabe qué tiene el jugador.
    # Mismo final que el del abuelo: salir primero con el 2 de Espadas perdería la salida.
    cpu = [Card("2", "Espadas"), Card("Rey", "Espadas"), Card("Rey", "Oros")]
    player = [Card("5", "Espadas"), Card("6", "Espadas")]
    engine = make_engine(mode, cpu=cpu, player=player, player_turn=False)
    engine.state.discard = [c for c in GameEngine.build_deck() if c not in cpu + player]
    assert engine.lead_by_cpu() != Card("2", "Espadas")


def test_defensive_mode_does_not_calculate_the_endgame() -> None:
    cpu = [Card("2", "Espadas"), Card("Rey", "Espadas"), Card("Rey", "Oros")]
    player = [Card("5", "Espadas"), Card("6", "Espadas")]
    engine = make_engine("defensivo", cpu=cpu, player=player, player_turn=False)
    engine.state.discard = [c for c in GameEngine.build_deck() if c not in cpu + player]
    assert engine.lead_by_cpu() == Card("Rey", "Oros")  # su carta más floja, sin más


# ------------------------------------------------------------------ modo abuelo


def test_abuelo_leads_a_suit_the_player_does_not_have() -> None:
    engine = make_engine(
        "abuelo",
        cpu=[Card("Rey", "Espadas"), Card("4", "Oros"), Card("Sota", "Copas")],
        player=[Card("As", "Espadas"), Card("2", "Espadas"), Card("7", "Copas")],
        deck=[Card("5", "Oros"), Card("3", "Bastos"), Card("6", "Bastos")],
        player_turn=False,
    )
    assert engine.lead_by_cpu() == Card("4", "Oros")


def test_abuelo_with_two_cards_plays_the_unbeatable_one_first() -> None:
    engine = make_engine(
        "abuelo",
        cpu=[Card("Rey", "Espadas"), Card("3", "Oros")],
        player=[Card("As", "Espadas"), Card("2", "Oros"), Card("7", "Copas")],
        deck=[Card("5", "Bastos")],
        player_turn=False,
    )
    assert engine.lead_by_cpu() == Card("Rey", "Espadas")


def test_abuelo_endgame_search_finds_the_winning_line() -> None:
    # Mazo vacío. Salir por Oros (el jugador no tiene) le endosa la carta y conserva la salida;
    # después el Rey de Espadas es imbatible. Salir primero con el 2 de Espadas perdería la salida.
    engine = make_engine(
        "abuelo",
        cpu=[Card("2", "Espadas"), Card("Rey", "Espadas"), Card("Rey", "Oros")],
        player=[Card("5", "Espadas"), Card("6", "Espadas")],
        player_turn=False,
    )
    assert engine.lead_by_cpu() != Card("2", "Espadas")


@pytest.mark.parametrize("mode", list(CPU_MODES))
def test_full_matches_finish_and_never_lose_or_duplicate_cards(mode: str) -> None:
    for seed in range(60):
        engine = GameEngine(rng=random.Random(seed))
        engine.new_match(mode=mode, player_starts=seed % 2 == 0)
        st = engine.state
        for _ in range(400):
            if engine.check_match_end():
                break
            cards = st.player_hand + st.cpu_hand + st.deck + st.discard
            assert len(cards) == 40 and len(set(cards)) == 40
            if st.turn_player:
                engine.lead_by_player(engine.suggest_player_move())
                engine.respond_by_cpu()
            else:
                engine.lead_by_cpu()
                while engine.player_can_draw_for_response():
                    engine.draw_one_for_player_response()
                if engine.player_must_take_lead():
                    engine.player_cannot_respond_take_lead()
                else:
                    engine.respond_by_player(engine.suggest_player_move())
            engine.resolve_trick()
            engine.clear_table()
        assert st.match_result is not None


def test_abuelo_is_the_hardest_mode() -> None:
    def cpu_wins(mode: str) -> int:
        wins = 0
        for seed in range(200):
            engine = GameEngine(rng=random.Random(seed))
            engine.new_match(mode=mode, player_starts=seed % 2 == 0)
            while not engine.check_match_end():
                if engine.state.turn_player:
                    engine.lead_by_player(engine.suggest_player_move())
                    engine.respond_by_cpu()
                else:
                    engine.lead_by_cpu()
                    while engine.player_can_draw_for_response():
                        engine.draw_one_for_player_response()
                    if engine.player_must_take_lead():
                        engine.player_cannot_respond_take_lead()
                    else:
                        engine.respond_by_player(engine.suggest_player_move())
                engine.resolve_trick()
                engine.clear_table()
            wins += engine.state.match_result == "CPU"
        return wins

    assert cpu_wins("abuelo") > cpu_wins("normal") + 20


# ------------------------------------------------------- respuesta del jugador


def test_player_must_follow_suit() -> None:
    engine = make_engine(
        player=[Card("As", "Copas"), Card("4", "Oros")], cpu=[Card("Rey", "Copas"), Card("2", "Bastos")], player_turn=False
    )
    engine.state.cpu_hand = [Card("Rey", "Copas")]
    engine.lead_by_cpu()
    with pytest.raises(ValueError, match="palo Copas"):
        engine.respond_by_player(1)
    assert engine.respond_by_player(0) == Card("As", "Copas")


def test_player_draws_one_by_one_until_suit_appears() -> None:
    engine = make_engine(
        player=[Card("4", "Oros")],
        cpu=[Card("Rey", "Copas")],
        deck=[Card("2", "Copas"), Card("5", "Bastos")],
        player_turn=False,
    )
    engine.lead_by_cpu()
    assert engine.player_must_draw_for_response() and engine.player_can_draw_for_response()
    with pytest.raises(ValueError, match="robar"):
        engine.respond_by_player(0)
    with pytest.raises(ValueError):
        engine.player_cannot_respond_take_lead()

    assert engine.draw_one_for_player_response() == Card("5", "Bastos")
    assert engine.draw_one_for_player_response() == Card("2", "Copas")
    assert not engine.player_must_draw_for_response()
    with pytest.raises(ValueError, match="Ya tienes"):
        engine.draw_one_for_player_response()

    assert engine.suggest_player_move() == 2
    engine.respond_by_player(2)
    assert engine.resolve_trick().winner == "Jugador"


def test_player_takes_lead_card_when_deck_runs_out() -> None:
    engine = make_engine(
        player=[Card("4", "Oros")], cpu=[Card("Rey", "Copas"), Card("3", "Bastos")], deck=[Card("5", "Bastos")], player_turn=False
    )
    engine.state.cpu_hand = [Card("Rey", "Copas"), Card("3", "Espadas")]
    engine.cpu_mode = "defensivo"
    lead = engine.lead_by_cpu()
    engine.draw_one_for_player_response()
    assert engine.player_must_take_lead()
    assert engine.player_cannot_respond_take_lead() == lead
    assert lead in engine.state.player_hand
    with pytest.raises(ValueError):
        engine.player_cannot_respond_take_lead()

    summary = engine.resolve_trick()
    assert summary.winner == "CPU" and summary.lead_taken
    assert engine.state.turn_player is False


def test_suggestion_counts_cards_when_leading_and_answers_with_lowest_winner() -> None:
    # Los demás Bastos ya han salido: la CPU no puede tenerlos y se llevará la carta.
    engine = make_engine(
        player=[Card("Rey", "Espadas"), Card("3", "Bastos"), Card("As", "Oros")],
        cpu=[Card("4", "Oros"), Card("6", "Copas")],
        deck=[Card("5", "Oros"), Card("2", "Copas")],
    )
    engine.state.discard = others_of_suit("Bastos", "3")
    assert engine.suggest_player_move() == 1

    engine = make_engine(
        player=[Card("As", "Copas"), Card("3", "Copas"), Card("7", "Copas")],
        cpu=[Card("5", "Copas")],
        deck=[Card("4", "Oros")],
        player_turn=False,
    )
    engine.lead_by_cpu()
    assert engine.suggest_player_move() == 1


def test_suggestion_calculates_the_endgame_from_the_discard_pile() -> None:
    player = [Card("2", "Espadas"), Card("Rey", "Espadas"), Card("Rey", "Oros")]
    cpu = [Card("5", "Espadas"), Card("6", "Espadas")]
    engine = make_engine(player=player, cpu=cpu)
    engine.state.discard = [c for c in GameEngine.build_deck() if c not in cpu + player]
    assert engine.suggest_player_move() != 0  # salir con el 2 de Espadas perdería la salida


def test_suggestion_does_not_depend_on_the_cpu_hand() -> None:
    def suggestion(cpu: list[Card], deck: list[Card]) -> int | None:
        engine = make_engine(player=[Card("Rey", "Espadas"), Card("3", "Bastos"), Card("As", "Oros")], cpu=cpu, deck=deck)
        return engine.suggest_player_move()

    a, b, c, d = Card("4", "Oros"), Card("6", "Copas"), Card("5", "Bastos"), Card("2", "Espadas")
    assert suggestion([a, b], [c, d]) == suggestion([c, d], [a, b])


# ------------------------------------------------------------ turnos y cierre


def test_turn_and_phase_validation() -> None:
    engine = make_engine(player=[Card("7", "Espadas"), Card("2", "Oros")], cpu=[Card("As", "Espadas"), Card("3", "Oros")])
    with pytest.raises(ValueError):
        engine.lead_by_cpu()
    with pytest.raises(ValueError):
        engine.respond_by_cpu()
    with pytest.raises(ValueError):
        engine.resolve_trick()
    with pytest.raises(ValueError):
        engine.lead_by_player(9)

    engine.lead_by_player(0)
    with pytest.raises(ValueError):
        engine.lead_by_player(0)
    with pytest.raises(ValueError, match="respuesta"):
        engine.resolve_trick()
    engine.respond_by_cpu()
    engine.resolve_trick()
    with pytest.raises(ValueError):
        engine.resolve_trick()
    assert engine.state.discard == [Card("7", "Espadas"), Card("As", "Espadas")]


def test_match_end_is_decided_between_tricks_and_counted_once() -> None:
    engine = make_engine(player=[Card("7", "Espadas")], cpu=[Card("As", "Espadas"), Card("3", "Oros")])
    engine.lead_by_player(0)
    assert engine.check_match_end() is None  # la baza sigue en la mesa
    engine.respond_by_cpu()
    engine.resolve_trick()
    engine.clear_table()

    assert engine.check_match_end() == "Jugador"
    assert engine.check_match_end() == "Jugador"
    assert engine.state.victories == 1
    with pytest.raises(ValueError, match="terminado"):
        engine.lead_by_player(0)


def test_both_out_of_cards_is_a_draw() -> None:
    engine = make_engine(player=[Card("7", "Espadas")], cpu=[Card("As", "Espadas")])
    engine.lead_by_player(0)
    engine.respond_by_cpu()
    engine.resolve_trick()
    engine.clear_table()
    assert engine.check_match_end() == "Empate"
    assert engine.state.draws == 1


def test_winner_of_previous_match_starts_the_next_one() -> None:
    engine = make_engine(player=[Card("7", "Espadas"), Card("2", "Oros")], cpu=[Card("As", "Copas")], player_turn=False)
    engine.lead_by_cpu()
    engine.player_cannot_respond_take_lead()
    engine.resolve_trick()
    engine.clear_table()
    assert engine.check_match_end() == "CPU"

    engine.new_match()
    assert engine.state.turn_player is False
    engine.new_match(player_starts=True)
    assert engine.state.turn_player is True
