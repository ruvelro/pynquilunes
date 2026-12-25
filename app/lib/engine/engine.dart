/// Reglas y estado de Quinquis. Port de `quinquis/engine.py`: mismas reglas,
/// mismas decisiones de la CPU y mismos textos de historial.
library;

import 'dart:math';

import 'models.dart';

/// Jugada que las reglas no permiten en este momento.
class GameError implements Exception {
  GameError(this.message);

  final String message;

  @override
  String toString() => message;
}

class TrickSummary {
  TrickSummary({
    required this.leader,
    required this.responder,
    required this.playerCard,
    required this.cpuCard,
    required this.winner,
    required this.note,
    required this.leadTaken,
  });

  final String leader;
  final String responder;
  final Card? playerCard;
  final Card? cpuCard;

  /// "Jugador" o "CPU".
  final String winner;
  final String note;

  /// True si quien respondía no pudo seguir el palo y se llevó la carta de salida.
  final bool leadTaken;
}

class CpuResponse {
  CpuResponse(this.drawn, this.card, this.responded);

  final List<Card> drawn;
  final Card? card;
  final bool responded;
}

class GameState {
  List<Card> playerHand = [];
  List<Card> cpuHand = [];
  List<Card> deck = [];
  List<Card> discard = [];
  bool turnPlayer = true;
  Card? tablePlayer;
  Card? tableCpu;
  bool? trickLeaderPlayer;

  /// Quien respondía no pudo seguir el palo y se llevó la carta de salida a la
  /// mano: la mesa queda vacía y `takenCard` recuerda cuál era hasta `clearTable()`.
  bool leadTaken = false;
  Card? takenCard;
  bool trickResolved = false;
  List<String> history = [];
  int victories = 0;
  int defeats = 0;
  int draws = 0;
  Winner? matchResult;
}

T _firstMax<T>(Iterable<T> items, Comparable Function(T) key) {
  final it = items.iterator..moveNext();
  var best = it.current;
  var bestKey = key(best);
  while (it.moveNext()) {
    final k = key(it.current);
    if (k.compareTo(bestKey) > 0) {
      best = it.current;
      bestKey = k;
    }
  }
  return best;
}

/// El motor no hace entrada/salida: la interfaz lo dirige.
///
/// Ciclo de una baza:
///   1. `leadByPlayer(i)` o `leadByCpu()`.
///   2. Responde el otro: `respondByCpu()`, o bien el jugador con
///      `respondByPlayer(i)`; si no tiene el palo, `drawOneForPlayerResponse()`
///      hasta que le salga y, si el mazo se agota, `playerCannotRespondTakeLead()`.
///   3. `resolveTrick()`, `clearTable()` y `checkMatchEnd()`.
class GameEngine {
  GameEngine({Random? rng}) : rng = rng ?? Random();

  final Random rng;
  final GameState state = GameState();
  String cpuMode = 'normal';

  /// Quién abre la siguiente partida: el ganador de la anterior (en empate no cambia).
  bool playerStartsNext = true;

  // ---------------------------------------------------------------- partida

  static List<Card> buildDeck() => [
    for (final palo in palosEB)
      for (final valor in ordenEB) Card(valor, palo),
    for (final palo in palosCO)
      for (final valor in ordenCO) Card(valor, palo),
  ];

  /// Empieza una partida. Sin `playerStarts` sale el ganador de la anterior.
  void newMatch({String mode = 'normal', bool? playerStarts}) {
    final st = state;
    st.playerHand = [];
    st.cpuHand = [];
    st.discard = [];
    st.history = [];
    clearTable();
    st.turnPlayer = playerStarts ?? playerStartsNext;
    st.matchResult = null;
    cpuMode = normalizeMode(mode);

    st.deck = buildDeck()..shuffle(rng);
    for (var i = 0; i < 4; i++) {
      st.playerHand.add(st.deck.removeLast());
      st.cpuHand.add(st.deck.removeLast());
    }
  }

  bool get trickInProgress =>
      state.tablePlayer != null || state.tableCpu != null || state.leadTaken;

  /// Devuelve el resultado si la partida ha terminado. Solo se decide entre bazas.
  Winner? checkMatchEnd() {
    final st = state;
    if (st.matchResult != null) return st.matchResult;
    if (trickInProgress) return null;

    final pj = st.playerHand.length;
    final pc = st.cpuHand.length;
    if (pj == 0 && pc == 0) {
      st.draws++;
      st.matchResult = Winner.empate;
    } else if (pj == 0) {
      st.victories++;
      st.matchResult = Winner.jugador;
      playerStartsNext = true;
    } else if (pc == 0) {
      st.defeats++;
      st.matchResult = Winner.cpu;
      playerStartsNext = false;
    }
    return st.matchResult;
  }

  // ---------------------------------------------------------- utilidades IA

  bool _hasSuit(List<Card> hand, String suit) => hand.any((c) => c.palo == suit);

  Card _strongest(Iterable<Card> cards) => _firstMax(cards, (c) => c.strength);

  Card _weakest(Iterable<Card> cards) => _firstMax(cards, (c) => -c.strength);

  Card? _lowestWinning(List<Card> cards, Card target) {
    final winning = cards.where((c) => c.strength > target.strength).toList();
    return winning.isEmpty ? null : _weakest(winning);
  }

  static Map<String, List<Card>> _bySuit(List<Card> cards) {
    final out = <String, List<Card>>{};
    for (final c in cards) {
      out.putIfAbsent(c.palo, () => []).add(c);
    }
    return out;
  }

  // ----------------------------------------------------------- modo abuelo
  //
  // El abuelo hace trampa: ve la mano del jugador y lleva la cuenta de qué cartas
  // quedan en el mazo (no su orden). Su plan es salir por palos que el jugador no
  // tiene para obligarle a robar, y conservar la salida siempre que pueda. Cuando
  // el mazo se agota ya no hay azar y calcula la partida con una búsqueda minimax.

  double _abueloLeadScore(Card card, Map<String, List<Card>> playerBySuit) {
    final deck = state.deck;
    final inPlayer = playerBySuit[card.palo] ?? const <Card>[];
    final keep = -0.05 * card.strength; // a igualdad, gasta la carta más floja

    if (inPlayer.isEmpty) {
      final inDeck = deck.where((c) => c.palo == card.palo).toList();
      if (inDeck.isEmpty) {
        // Roba el mazo entero sin encontrar el palo y además se lleva la carta.
        return 100.0 + deck.length;
      }
      final expectedDraws = (deck.length + 1) / (inDeck.length + 1);
      final pKeepLead =
          inDeck.where((c) => c.strength < card.strength).length /
          inDeck.length;
      // Aquí sí interesa la carta fuerte: con ella se conserva la salida.
      return 10.0 + 2.0 * expectedDraws + 4.0 * pKeepLead;
    }

    if (inPlayer.every((c) => c.strength < card.strength)) {
      // No puede ganarla: el abuelo conserva la salida. Mejor si le deja sin palo.
      return 5.0 + (inPlayer.length == 1 ? 3.0 : 0.0) + keep;
    }
    // Perderá la salida: que sea con la carta que menos vale.
    return -2.0 + keep;
  }

  Card _chooseAbueloLead() {
    final st = state;
    if (st.deck.isEmpty) {
      final best = _searchBestMove(st.cpuHand, st.playerHand, null);
      if (best != null) return best;
    }
    final playerBySuit = _bySuit(st.playerHand);
    if (st.cpuHand.length == 2) {
      // Con dos cartas, una salida que no se puede perder es victoria segura.
      for (final card in st.cpuHand) {
        final inPlayer = playerBySuit[card.palo] ?? const <Card>[];
        if (inPlayer.isNotEmpty &&
            inPlayer.every((c) => c.strength < card.strength)) {
          return card;
        }
      }
    }
    return _firstMax(st.cpuHand, (c) => _abueloLeadScore(c, playerBySuit));
  }

  Card _chooseAbueloResponse(List<Card> sameSuit, Card opponentCard) {
    if (state.deck.isEmpty) {
      final best = _searchBestMove(
        state.cpuHand,
        state.playerHand,
        opponentCard,
      );
      if (best != null) return best;
    }
    return _lowestWinning(sameSuit, opponentCard) ?? _weakest(sameSuit);
  }

  /// Minimax con mazo vacío: mejor carta de `mine` contra la mano `theirs`.
  ///
  /// `lead` es la carta con la que ha salido el rival si toca responder (ya fuera
  /// de su mano). Dentro, "cpu" es quien decide y "player" su rival.
  ///
  /// Las manos se manejan como listas ordenadas de identificadores (posición de
  /// la carta en la baraja), de modo que `id ~/ 10` es el palo e `id % 10` la fuerza.
  static Card? _searchBestMove(
    Iterable<Card> mine,
    Iterable<Card> theirs,
    Card? lead,
  ) {
    final all = buildDeck();
    int idOf(Card c) => all.indexOf(c);
    List<int> ids(Iterable<Card> cards) => cards.map(idOf).toList()..sort();
    List<int> without(List<int> hand, int id) => [
      for (final x in hand)
        if (x != id) x,
    ];
    List<int> withCard(List<int> hand, int id) => [...hand, id]..sort();

    final cpu = ids(mine);
    final player = ids(theirs);
    final total = cpu.length + player.length;
    final depth = total <= 8
        ? 12
        : total <= 12
        ? 5
        : total <= 18
        ? 3
        : 2;
    final memo = <String, double>{};

    double? evaluate(List<int> c, List<int> p) {
      if (c.isEmpty && p.isEmpty) return 0.0;
      if (p.isEmpty) return -1.0;
      if (c.isEmpty) return 1.0;
      return null;
    }

    late double Function(List<int>, List<int>, bool, int) leadValue;

    double afterTrick(List<int> c, List<int> p, bool cpuLeads, int d) {
      final end = evaluate(c, p);
      if (end != null) return end;
      if (d <= 0) {
        return ((p.length - c.length) / 10.0).clamp(-0.9, 0.9).toDouble();
      }
      final key = '${c.join(',')}|${p.join(',')}|$cpuLeads|$d';
      return memo[key] ??= leadValue(c, p, cpuLeads, d);
    }

    /// Valor (para la CPU) de cada respuesta posible a `card`.
    List<(int?, double)> responseValues(
      List<int> c,
      List<int> p,
      bool cpuLeads,
      int card,
      int d,
    ) {
      final suit = card ~/ 10;
      if (cpuLeads) {
        final c2 = without(c, card);
        final answers = p.where((r) => r ~/ 10 == suit).toList();
        if (answers.isEmpty) {
          return [(null, afterTrick(c2, withCard(p, card), true, d - 1))];
        }
        return [
          for (final r in answers)
            (r, afterTrick(c2, without(p, r), card > r, d - 1)),
        ];
      }
      final p2 = without(p, card);
      final answers = c.where((r) => r ~/ 10 == suit).toList();
      if (answers.isEmpty) {
        return [(null, afterTrick(withCard(c, card), p2, false, d - 1))];
      }
      return [
        for (final r in answers)
          (r, afterTrick(without(c, r), p2, r > card, d - 1)),
      ];
    }

    leadValue = (c, p, cpuLeads, d) {
      if (cpuLeads) {
        return c
            .map(
              (card) => responseValues(
                c,
                p,
                true,
                card,
                d,
              ).map((e) => e.$2).reduce(min),
            )
            .reduce(max);
      }
      return p
          .map(
            (card) => responseValues(
              c,
              p,
              false,
              card,
              d,
            ).map((e) => e.$2).reduce(max),
          )
          .reduce(min);
    };

    // (valor, carta): a igualdad de valor se prefiere la carta más floja.
    final scored = <(double, int)>[];
    if (lead == null) {
      for (final card in cpu) {
        final value = responseValues(
          cpu,
          player,
          true,
          card,
          depth,
        ).map((e) => e.$2).reduce(min);
        scored.add((value, card));
      }
    } else {
      // La carta del jugador ya está en la mesa, fuera de su mano.
      final leadId = idOf(lead);
      for (final (r, v) in responseValues(
        cpu,
        withCard(player, leadId),
        false,
        leadId,
        depth,
      )) {
        if (r != null) scored.add((v, r));
      }
    }
    if (scored.isEmpty) return null;
    var best = scored.first;
    for (final item in scored.skip(1)) {
      if (item.$1 > best.$1 ||
          (item.$1 == best.$1 && item.$2 % 10 < best.$2 % 10)) {
        best = item;
      }
    }
    return all[best.$2];
  }

  // --------------------------------------------------------- decisiones CPU

  /// Con el mazo agotado, la CPU sabe por descarte qué cartas tiene el jugador
  /// y calcula el final.
  Card? _countedEndgameMove(Card? lead) {
    final st = state;
    if (st.deck.isNotEmpty || cpuMode == 'defensivo') return null;
    return _searchBestMove(st.cpuHand, _unseenFrom(st.cpuHand), lead);
  }

  Card _chooseCpuLead() {
    final st = state;
    final hand = st.cpuHand;
    if (cpuMode == 'abuelo') return _chooseAbueloLead();
    if (cpuMode == 'defensivo') return _weakest(hand);
    final best = _countedEndgameMove(null);
    if (best != null) return best;
    if (cpuMode == 'agresivo') {
      // Cuenta las cartas que han salido y sale por donde más daño espera hacer.
      final unseen = _unseenFrom(hand);
      return _firstMax(
        hand,
        (c) => _countedLeadScore(
          c,
          unseen,
          st.playerHand.length,
          st.deck.length,
        ),
      );
    }
    return _strongest(hand);
  }

  Card? _chooseCpuResponse(String suit, Card opponentCard) {
    final sameSuit = state.cpuHand.where((c) => c.palo == suit).toList();
    if (sameSuit.isEmpty) return null;
    if (cpuMode == 'abuelo') {
      return _chooseAbueloResponse(sameSuit, opponentCard);
    }
    final best = _countedEndgameMove(opponentCard);
    if (best != null) return best;
    if (cpuMode == 'agresivo') {
      final winning = sameSuit
          .where((c) => c.strength > opponentCard.strength)
          .toList();
      return winning.isNotEmpty ? _strongest(winning) : _weakest(sameSuit);
    }
    // Defensivo y normal: gana con lo justo; si no puede, suelta la peor del palo.
    return _lowestWinning(sameSuit, opponentCard) ?? _weakest(sameSuit);
  }

  // ----------------------------------------------------------------- salida

  void _requireNoTrick() {
    if (state.matchResult != null) {
      throw GameError('La partida ya ha terminado.');
    }
    if (trickInProgress) throw GameError('Ya hay una baza en curso.');
  }

  Card leadByPlayer(int handIndex) {
    final st = state;
    _requireNoTrick();
    if (!st.turnPlayer) {
      throw GameError('No es el turno del jugador para salir.');
    }
    if (handIndex < 0 || handIndex >= st.playerHand.length) {
      throw GameError('Índice de carta inválido.');
    }

    final card = st.playerHand.removeAt(handIndex);
    st.tablePlayer = card;
    st.trickLeaderPlayer = true;
    st.turnPlayer = false;
    st.history.add('Jugador sale con $card.');
    return card;
  }

  Card leadByCpu() {
    final st = state;
    _requireNoTrick();
    if (st.turnPlayer) throw GameError('No es el turno de la CPU para salir.');
    if (st.cpuHand.isEmpty) {
      throw GameError('La CPU no tiene cartas para salir.');
    }

    final card = _chooseCpuLead();
    st.cpuHand.remove(card);
    st.tableCpu = card;
    st.trickLeaderPlayer = false;
    st.turnPlayer = true;
    st.history.add('CPU sale con $card.');
    return card;
  }

  // ---------------------------------------------------- respuesta del jugador

  Card _requirePlayerResponsePhase() {
    final st = state;
    final lead = st.tableCpu;
    if (lead == null ||
        st.tablePlayer != null ||
        st.leadTaken ||
        st.trickResolved) {
      throw GameError('El jugador no está en fase de respuesta.');
    }
    return lead;
  }

  bool get playerResponsePending =>
      state.tableCpu != null &&
      state.tablePlayer == null &&
      !state.leadTaken &&
      !state.trickResolved;

  /// True si al jugador le toca responder y no tiene el palo de salida.
  bool get playerMustDrawForResponse =>
      playerResponsePending &&
      !_hasSuit(state.playerHand, state.tableCpu!.palo);

  bool get playerCanDrawForResponse =>
      playerMustDrawForResponse && state.deck.isNotEmpty;

  /// True si no tiene el palo, el mazo está vacío y solo le queda llevarse la carta.
  bool get playerMustTakeLead =>
      playerMustDrawForResponse && state.deck.isEmpty;

  Card respondByPlayer(int handIndex) {
    final st = state;
    final suit = _requirePlayerResponsePhase().palo;
    if (!_hasSuit(st.playerHand, suit)) {
      throw GameError('No tienes palo $suit: debes robar del mazo.');
    }
    if (handIndex < 0 || handIndex >= st.playerHand.length) {
      throw GameError('Debes elegir una carta válida para responder.');
    }
    final card = st.playerHand[handIndex];
    if (card.palo != suit) throw GameError('Debes responder con palo $suit.');
    st.playerHand.removeAt(handIndex);
    st.tablePlayer = card;
    st.history.add('Jugador responde con $card.');
    return card;
  }

  Card drawOneForPlayerResponse() {
    final st = state;
    final suit = _requirePlayerResponsePhase().palo;
    if (_hasSuit(st.playerHand, suit)) {
      throw GameError(
        'Ya tienes palo $suit; debes responder jugando una carta.',
      );
    }
    if (st.deck.isEmpty) {
      throw GameError('No quedan cartas en el mazo para robar.');
    }

    final card = st.deck.removeLast();
    st.playerHand.add(card);
    st.history.add('Jugador roba $card.');
    return card;
  }

  Card playerCannotRespondTakeLead() {
    final st = state;
    final lead = _requirePlayerResponsePhase();
    final suit = lead.palo;
    if (_hasSuit(st.playerHand, suit)) {
      throw GameError('Aún puedes responder con palo $suit.');
    }
    if (st.deck.isNotEmpty) {
      throw GameError(
        'Aún debes robar cartas del mazo para intentar responder.',
      );
    }

    st.playerHand.add(lead);
    st.tableCpu = null;
    st.takenCard = lead;
    st.leadTaken = true;
    st.history.add('Jugador no pudo responder y toma la carta de la CPU.');
    return lead;
  }

  /// Cartas que no ha visto el dueño de `hand`: están en el mazo o en la mano
  /// del rival.
  List<Card> _unseenFrom(List<Card> hand) {
    final st = state;
    final seen = {...hand, ...st.discard, st.tablePlayer, st.tableCpu};
    return buildDeck().where((c) => !seen.contains(c)).toList();
  }

  /// Combinaciones de `n` elementos tomados de `k` en `k`.
  static double _comb(int n, int k) {
    if (k < 0 || k > n) return 0;
    var result = 1.0;
    for (var i = 1; i <= min(k, n - k); i++) {
      result = result * (n - i + 1) / i;
    }
    return result;
  }

  /// Lo que promete salir con `card` contando cartas, sin saber cuáles tiene
  /// el rival (que tiene `rivalCards`).
  double _countedLeadScore(
    Card card,
    List<Card> unseen,
    int rivalCards,
    int deckCards,
  ) {
    final total = unseen.length;
    final same = unseen.where((c) => c.palo == card.palo).toList();
    final higher = same.where((c) => c.strength > card.strength).length;
    final hands = _comb(total, rivalCards);
    final pVoid = _comb(total - same.length, rivalCards) / hands;
    final pCannotBeat = _comb(total - higher, rivalCards) / hands;
    final pWin = pCannotBeat - pVoid;
    final pLose = 1.0 - pCannotBeat;

    final double voidValue;
    if (same.isEmpty) {
      // Roba todo el mazo y además se lleva la carta.
      voidValue = 100.0 + deckCards;
    } else {
      final expectedDraws = (deckCards + 1) / (same.length + 1);
      voidValue = 10.0 + 2.0 * expectedDraws + 4.0 * (1 - higher / same.length);
    }
    final keep = -0.05 * card.strength; // a igualdad, gasta la carta más floja
    return pVoid * voidValue + pWin * 5.0 - pLose * 2.0 + keep;
  }

  /// Índice de la carta recomendada. Null si no toca jugar carta.
  ///
  /// No mira la mano de la CPU: cuenta las cartas que ya han salido, como haría
  /// un buen jugador. Con el mazo agotado eso basta para saber qué le queda.
  int? suggestPlayerMove() {
    final st = state;
    final hand = st.playerHand;
    if (hand.isEmpty || st.matchResult != null) return null;
    final unseen = _unseenFrom(hand);
    if (playerResponsePending) {
      final lead = st.tableCpu!;
      final sameSuit = hand.where((c) => c.palo == lead.palo).toList();
      if (sameSuit.isEmpty) return null;
      final best =
          (st.deck.isEmpty ? _searchBestMove(hand, unseen, lead) : null) ??
          _lowestWinning(sameSuit, lead) ??
          _weakest(sameSuit);
      return hand.indexOf(best);
    }
    if (!trickInProgress && st.turnPlayer) {
      final best =
          (st.deck.isEmpty ? _searchBestMove(hand, unseen, null) : null) ??
          _firstMax<Card>(
            hand,
            (c) => _countedLeadScore(
              c,
              unseen,
              st.cpuHand.length,
              st.deck.length,
            ),
          );
      return hand.indexOf(best);
    }
    return null;
  }

  // ----------------------------------------------------- respuesta de la CPU

  /// La CPU responde: si no tiene el palo roba hasta encontrarlo y, si el mazo
  /// se acaba, se lleva la carta de salida.
  CpuResponse respondByCpu() {
    final st = state;
    final lead = st.tablePlayer;
    if (lead == null ||
        st.tableCpu != null ||
        st.leadTaken ||
        st.trickResolved) {
      throw GameError('La CPU no está en fase de respuesta.');
    }

    final suit = lead.palo;
    final drawn = <Card>[];
    while (!_hasSuit(st.cpuHand, suit) && st.deck.isNotEmpty) {
      final card = st.deck.removeLast();
      st.cpuHand.add(card);
      drawn.add(card);
    }

    if (!_hasSuit(st.cpuHand, suit)) {
      st.cpuHand.add(lead);
      st.tablePlayer = null;
      st.takenCard = lead;
      st.leadTaken = true;
      if (drawn.isNotEmpty) {
        st.history.add('CPU roba ${drawn.length} carta(s) sin encontrar $suit.');
      }
      st.history.add('CPU no pudo responder y toma la carta del jugador.');
      return CpuResponse(drawn, null, false);
    }

    final card = _chooseCpuResponse(suit, lead)!;
    st.cpuHand.remove(card);
    st.tableCpu = card;
    if (drawn.isNotEmpty) {
      st.history.add('CPU roba ${drawn.length} carta(s) y responde con $card.');
    } else {
      st.history.add('CPU responde con $card.');
    }
    return CpuResponse(drawn, card, true);
  }

  // ----------------------------------------------------------------- cierre

  TrickSummary resolveTrick() {
    final st = state;
    if (!trickInProgress) throw GameError('No hay baza activa para resolver.');
    if (st.trickResolved) throw GameError('La baza ya está resuelta.');
    final leaderPlayer = st.trickLeaderPlayer;
    if (leaderPlayer == null) {
      throw GameError('No hay información del líder de la baza.');
    }

    var playerCard = st.tablePlayer;
    var cpuCard = st.tableCpu;
    final leader = leaderPlayer ? 'Jugador' : 'CPU';
    final responder = leaderPlayer ? 'CPU' : 'Jugador';

    final String winner;
    final String note;
    if (playerCard != null && cpuCard != null) {
      // El motor obliga a seguir el palo: siempre se comparan cartas del mismo palo.
      winner = playerCard.strength > cpuCard.strength ? 'Jugador' : 'CPU';
      note = 'Gana la baza ${winner == 'Jugador' ? 'el Jugador' : 'la CPU'}.';
      st.discard.addAll([playerCard, cpuCard]);
    } else if (st.leadTaken) {
      // La carta ya está en la mano de quien se la llevó; el resumen la sigue mostrando.
      if (leaderPlayer) {
        playerCard = st.takenCard;
      } else {
        cpuCard = st.takenCard;
      }
      winner = leader;
      note = '$responder no pudo responder: $leader conserva la salida.';
    } else {
      throw GameError('Falta la respuesta a la carta de salida.');
    }

    st.turnPlayer = winner == 'Jugador';
    st.trickResolved = true;
    st.history.add('Resultado de baza: $note');
    return TrickSummary(
      leader: leader,
      responder: responder,
      playerCard: playerCard,
      cpuCard: cpuCard,
      winner: winner,
      note: note,
      leadTaken: st.leadTaken,
    );
  }

  void clearTable() {
    final st = state;
    st.tablePlayer = null;
    st.tableCpu = null;
    st.trickLeaderPlayer = null;
    st.leadTaken = false;
    st.takenCard = null;
    st.trickResolved = false;
  }
}
