from quinquis.engine import GameEngine
from quinquis.models import Card


def test_cpu_discards_lowest_same_suit_when_cannot_win() -> None:
    engine = GameEngine()
    engine.new_match(mode="normal", player_starts=True)
    st = engine.state

    st.player_hand = []
    st.cpu_hand = [Card("3", "Copas"), Card("Caballo", "Copas")]
    st.deck = []
    st.turn_player = True

    st.table_player = Card("As", "Copas")
    st.trick_leader_player = True
    _, card, responded = engine.respond_by_cpu()

    assert responded is True
    assert card == Card("Caballo", "Copas")


def test_cpu_plays_lowest_winning_card_when_possible() -> None:
    engine = GameEngine()
    engine.new_match(mode="normal", player_starts=True)
    st = engine.state

    st.player_hand = []
    st.cpu_hand = [Card("As", "Copas"), Card("Sota", "Copas")]
    st.deck = []
    st.turn_player = True
    st.table_player = Card("Caballo", "Copas")
    st.trick_leader_player = True

    _, card, responded = engine.respond_by_cpu()

    assert responded is True
    assert card == Card("Sota", "Copas")


def test_player_must_follow_suit() -> None:
    engine = GameEngine()
    engine.new_match(mode="facil", player_starts=False)
    st = engine.state

    st.player_hand = [Card("As", "Copas"), Card("4", "Oros")]
    st.cpu_hand = []
    st.deck = []
    st.table_cpu = Card("Rey", "Copas")
    st.trick_leader_player = False
    st.turn_player = True

    try:
        engine.respond_by_player(1)
    except ValueError as exc:
        assert "palo Copas" in str(exc)
    else:
        raise AssertionError("Debía fallar al no seguir palo.")


def test_leader_keeps_turn_if_responder_cannot_respond() -> None:
    engine = GameEngine()
    engine.new_match(mode="normal", player_starts=True)
    st = engine.state

    st.player_hand = [Card("7", "Espadas")]
    st.cpu_hand = [Card("As", "Copas")]
    st.deck = []
    st.turn_player = True

    engine.lead_by_player(0)
    _, card, responded = engine.respond_by_cpu()

    assert responded is False
    assert card is None
    summary = engine.resolve_trick()
    assert summary.winner == "Jugador"
    assert engine.state.turn_player is True


def test_abuelo_response_can_trade_immediate_efficiency_for_future() -> None:
    lead = Card("5", "Copas")
    cpu_hand = [
        Card("Sota", "Bastos"),
        Card("6", "Bastos"),
        Card("2", "Copas"),
        Card("4", "Copas"),
    ]
    player_hand = [
        Card("5", "Oros"),
        Card("Sota", "Oros"),
        Card("6", "Espadas"),
        Card("Rey", "Bastos"),
    ]

    normal = GameEngine()
    normal.new_match(mode="normal", player_starts=True)
    st_n = normal.state
    st_n.cpu_hand = cpu_hand.copy()
    st_n.player_hand = player_hand.copy()
    st_n.deck = []
    st_n.table_player = lead
    st_n.trick_leader_player = True
    _, normal_card, _ = normal.respond_by_cpu()

    abuelo = GameEngine()
    abuelo.new_match(mode="abuelo", player_starts=True)
    st_a = abuelo.state
    st_a.cpu_hand = cpu_hand.copy()
    st_a.player_hand = player_hand.copy()
    st_a.deck = []
    st_a.table_player = lead
    st_a.trick_leader_player = True
    _, abuelo_card, _ = abuelo.respond_by_cpu()

    assert normal_card == Card("4", "Copas")
    assert abuelo_card == Card("2", "Copas")


def test_responder_draws_until_suit_plays_it_and_keeps_other_drawn_cards() -> None:
    engine = GameEngine()
    engine.new_match(mode="normal", player_starts=True)
    st = engine.state

    # Jugador abre con 2 de copas.
    st.table_player = Card("2", "Copas")
    st.trick_leader_player = True
    st.player_hand = []

    # CPU no tiene copas al inicio.
    st.cpu_hand = [Card("Rey", "Bastos")]

    # Orden de robo real con pop(): Espadas, Bastos, Oros, Oros, As-Copas.
    st.deck = [
        Card("As", "Copas"),
        Card("4", "Oros"),
        Card("6", "Oros"),
        Card("4", "Bastos"),
        Card("As", "Espadas"),
    ]

    drawn, played, responded = engine.respond_by_cpu()

    assert responded is True
    assert played == Card("As", "Copas")
    assert drawn == [
        Card("As", "Espadas"),
        Card("4", "Bastos"),
        Card("6", "Oros"),
        Card("4", "Oros"),
        Card("As", "Copas"),
    ]
    # La CPU conserva las robadas excepto la carta que jugó.
    assert st.cpu_hand == [
        Card("Rey", "Bastos"),
        Card("As", "Espadas"),
        Card("4", "Bastos"),
        Card("6", "Oros"),
        Card("4", "Oros"),
    ]

    summary = engine.resolve_trick()
    assert summary.winner == "CPU"


def test_aggressive_mode_uses_highest_winning_response() -> None:
    engine = GameEngine()
    engine.new_match(mode="agresivo", player_starts=True)
    st = engine.state

    st.player_hand = []
    st.cpu_hand = [Card("Sota", "Copas"), Card("As", "Copas"), Card("3", "Copas")]
    st.deck = []
    st.turn_player = True
    st.table_player = Card("Caballo", "Copas")
    st.trick_leader_player = True

    _, card, responded = engine.respond_by_cpu()
    assert responded is True
    assert card == Card("As", "Copas")


def test_defensive_mode_leads_with_weakest_card() -> None:
    engine = GameEngine()
    engine.new_match(mode="defensivo", player_starts=False)
    st = engine.state
    st.cpu_hand = [Card("As", "Copas"), Card("Rey", "Copas"), Card("7", "Espadas")]
    st.player_hand = []
    st.deck = []
    st.turn_player = False

    lead = engine.lead_by_cpu()
    assert lead == Card("Rey", "Copas")
