import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'engine/engine.dart';
import 'engine/models.dart';

/// Puntos de la mesa entre los que vuelan las cartas.
enum Anchor { cpuHand, deck, hand, cpuSlot, playerSlot }

/// Una carta en movimiento. La vista la anima y llama a `done` al llegar.
class Flight {
  Flight({
    required this.card,
    required this.from,
    required this.to,
    this.start,
  });

  /// Null: se ve el reverso.
  final Card? card;
  final Anchor from;
  final Anchor to;

  /// Posición exacta de salida (la carta que se tocó en la mano), si se conoce.
  final Offset? start;
  final Completer<void> _completer = Completer<void>();

  void done() {
    if (!_completer.isCompleted) _completer.complete();
  }
}

/// Dirige una partida: llama al motor, encadena las pausas y animaciones y
/// expone a la vista lo que tiene que pintar. Port del flujo de `quinquis/gui.py`.
class GameController extends ChangeNotifier {
  GameController({GameEngine? engine, this.animate = true})
    : engine = engine ?? GameEngine();

  final GameEngine engine;

  /// En los tests se desactiva para no esperar pausas ni animaciones.
  final bool animate;

  String mode = 'normal';
  bool busy = false;
  String message = '';
  int? hintIndex;

  /// "cpu" o "player": hueco de la mesa cuya carta ganó la baza.
  String? winnerSlot;
  bool showResult = false;

  /// Huecos cuya carta aún está volando hacia ellos.
  final Set<String> hiddenSlots = {};
  Flight? flight;

  /// Hay una mesa en pantalla que anima las cartas. Desde el menú no la hay.
  bool viewAttached = false;

  int _generation = 0;
  SharedPreferences? _prefs;

  GameState get state => engine.state;

  // ------------------------------------------------------------ arranque

  /// Recupera marcador, modo y la partida a medias, si la había. La partida
  /// nueva la empieza el jugador desde el menú.
  Future<void> start() async {
    try {
      final prefs = _prefs = await SharedPreferences.getInstance();
      state.victories = prefs.getInt('victories') ?? 0;
      state.defeats = prefs.getInt('defeats') ?? 0;
      state.draws = prefs.getInt('draws') ?? 0;
      final saved = prefs.getString('mode');
      if (saved != null && cpuModes.containsKey(saved)) mode = saved;
      engine.playerStartsNext = prefs.getBool('playerStartsNext') ?? true;
      _restoreGame(prefs.getString('game'));
    } catch (_) {
      // Sin almacenamiento se juega igual; solo no se recuerda el marcador.
    }
    notifyListeners();
  }

  // ------------------------------------------------------ partida guardada
  //
  // El sistema puede cerrar la app en cuanto pasa a segundo plano. La partida se
  // guarda cada vez que le toca al jugador (nunca a mitad de una animación) y
  // se recupera al volver a abrir.

  static List<String> _names(List<Card> cards) => [
    for (final c in cards) c.toString(),
  ];

  static Card _card(Object? name) {
    final parts = (name as String).split('-');
    final card = Card(parts[0], parts[1]);
    if (card.strength < 0) throw FormatException('Carta desconocida: $name');
    return card;
  }

  static List<Card> _cards(Object? names) => [
    for (final name in names as List) _card(name),
  ];

  void _saveGame() {
    final prefs = _prefs;
    if (prefs == null) return;
    final st = state;
    if (st.matchResult != null) {
      prefs.remove('game');
      return;
    }
    prefs.setString(
      'game',
      jsonEncode({
        'mode': mode,
        'player': _names(st.playerHand),
        'cpu': _names(st.cpuHand),
        'deck': _names(st.deck),
        'discard': _names(st.discard),
        'lead': st.tableCpu?.toString(),
        'history': st.history,
      }),
    );
  }

  /// Recupera la partida guardada. Devuelve false si no hay o no es válida.
  bool _restoreGame(String? saved) {
    if (saved == null) return false;
    try {
      final data = jsonDecode(saved) as Map<String, dynamic>;
      final player = _cards(data['player']);
      final cpu = _cards(data['cpu']);
      final deck = _cards(data['deck']);
      final discard = _cards(data['discard']);
      final lead = data['lead'] == null ? null : _card(data['lead']);
      final all = [...player, ...cpu, ...deck, ...discard, ?lead];
      // Tiene que ser la baraja entera, sin cartas repetidas, y con algo que jugar.
      if (all.length != 40 || all.toSet().length != 40 || player.isEmpty) {
        return false;
      }
      if (lead == null && cpu.isEmpty) return false;

      mode = normalizeMode(data['mode'] as String);
      engine.cpuMode = mode;
      engine.clearTable();
      state
        ..playerHand = player
        ..cpuHand = cpu
        ..deck = deck
        ..discard = discard
        ..history = [for (final line in data['history'] as List) line as String]
        ..matchResult = null
        ..turnPlayer = true
        ..tableCpu = lead
        ..trickLeaderPlayer = lead == null ? null : false;
    } catch (_) {
      return false;
    }
    busy = false;
    final lead = state.tableCpu;
    message = lead == null
        ? 'Te toca salir: elige una carta.'
        : _responsePrompt(lead);
    notifyListeners();
    return true;
  }

  /// Lo que tiene que hacer el jugador ante la salida `lead` de la CPU.
  String _responsePrompt(Card lead) {
    final suit = lead.palo;
    if (engine.playerCanDrawForResponse) {
      return 'No tienes $suit: roba del mazo.';
    }
    if (engine.playerMustTakeLead) {
      return 'No tienes $suit y no queda mazo: te llevas la carta.';
    }
    return 'La CPU sale con ${lead.nombre}. Responde con $suit.';
  }

  void _saveScore() {
    final prefs = _prefs;
    if (prefs == null) return;
    prefs.setInt('victories', state.victories);
    prefs.setInt('defeats', state.defeats);
    prefs.setInt('draws', state.draws);
    prefs.setBool('playerStartsNext', engine.playerStartsNext);
  }

  void resetScore() {
    state
      ..victories = 0
      ..defeats = 0
      ..draws = 0;
    _saveScore();
    notifyListeners();
  }

  // -------------------------------------------------------------- estado

  /// El jugador puede jugar una carta ahora mismo.
  bool get waitingForCard {
    if (busy || state.matchResult != null) return false;
    if (engine.playerResponsePending) return !engine.playerMustDrawForResponse;
    return !engine.trickInProgress && state.turnPlayer;
  }

  Set<int> get playableIndexes {
    if (!waitingForCard) return {};
    final lead = state.tableCpu;
    final hand = state.playerHand;
    return {
      for (var i = 0; i < hand.length; i++)
        if (lead == null || hand[i].palo == lead.palo) i,
    };
  }

  /// Al jugador le toca responder con un palo concreto.
  bool get followingSuit => waitingForCard && state.tableCpu != null;

  bool get canDraw => !busy && engine.playerCanDrawForResponse;

  bool get mustTake => !busy && engine.playerMustTakeLead;

  /// Hay una partida empezada y sin terminar.
  bool get inProgress => state.history.length > 1 && state.matchResult == null;

  // ------------------------------------------------------------- tiempos

  /// Espera `ms`. Devuelve false si entre tanto se empezó otra partida.
  Future<bool> _pause(int ms) async {
    final generation = _generation;
    if (animate) await Future<void>.delayed(Duration(milliseconds: ms));
    return generation == _generation;
  }

  Future<bool> _fly(Card? card, Anchor from, Anchor to, {Offset? start}) async {
    final generation = _generation;
    if (animate && viewAttached) {
      final f = flight = Flight(card: card, from: from, to: to, start: start);
      notifyListeners();
      await f._completer.future;
      if (flight == f) flight = null;
    }
    return generation == _generation;
  }

  /// La carta ya está en la mesa para el motor: se oculta mientras vuela.
  Future<bool> _landOnSlot(
    String slot,
    Card card,
    Anchor from, {
    Offset? start,
  }) async {
    hiddenSlots.add(slot);
    notifyListeners();
    final to = slot == 'cpu' ? Anchor.cpuSlot : Anchor.playerSlot;
    if (!await _fly(card, from, to, start: start)) return false;
    hiddenSlots.remove(slot);
    notifyListeners();
    return true;
  }

  // --------------------------------------------------------------- flujo

  void newMatch({String? newMode}) {
    _generation++;
    flight?.done();
    flight = null;
    if (newMode != null) {
      mode = normalizeMode(newMode);
      _prefs?.setString('mode', mode);
    }
    busy = false;
    hintIndex = null;
    winnerSlot = null;
    showResult = false;
    hiddenSlots.clear();
    engine.newMatch(mode: mode);
    _beginTrick();
  }

  Future<void> _beginTrick() async {
    hintIndex = null;
    winnerSlot = null;

    if (engine.checkMatchEnd() != null) {
      busy = false;
      showResult = true;
      message = '';
      _saveScore();
      _saveGame();
      notifyListeners();
      return;
    }

    final first = state.history.isEmpty;
    final notice = first && mode == 'abuelo' ? ' El abuelo te ve la mano.' : '';
    if (state.turnPlayer) {
      busy = false;
      message =
          (first
              ? 'Empiezas tú: elige una carta.'
              : 'Te toca salir: elige una carta.') +
          notice;
      _saveGame();
      notifyListeners();
      return;
    }

    busy = true;
    message =
        (first
            ? 'Empieza la CPU, que ganó la partida anterior.'
            : 'Sale la CPU…') +
        notice;
    notifyListeners();
    if (!await _pause(first ? 900 : 500)) return;
    await _cpuLeads();
  }

  Future<void> _cpuLeads() async {
    final card = engine.leadByCpu();
    message = 'La CPU sale con ${card.nombre}.';
    if (!await _landOnSlot('cpu', card, Anchor.cpuHand)) return;

    busy = false;
    message = _responsePrompt(card);
    _saveGame();
    notifyListeners();
  }

  /// Juega la carta `index` de la mano. `start` es dónde estaba dibujada.
  Future<void> playCard(int index, {Offset? start}) async {
    if (!playableIndexes.contains(index)) {
      final lead = state.tableCpu;
      if (waitingForCard && index < state.playerHand.length && lead != null) {
        message = 'Debes responder con ${lead.palo}.';
        notifyListeners();
      }
      return;
    }

    final leading = !engine.trickInProgress;
    final Card card;
    try {
      card = leading
          ? engine.leadByPlayer(index)
          : engine.respondByPlayer(index);
    } on GameError catch (e) {
      message = e.message;
      notifyListeners();
      return;
    }

    HapticFeedback.selectionClick();
    busy = true;
    hintIndex = null;
    message = '${leading ? 'Sales' : 'Respondes'} con ${card.nombre}.';
    if (!await _landOnSlot('player', card, Anchor.hand, start: start)) return;
    if (leading) {
      if (!await _pause(450)) return;
      await _cpuResponds();
    } else {
      if (!await _pause(350)) return;
      await _finishTrick();
    }
  }

  Future<void> _cpuResponds() async {
    final response = engine.respondByCpu();
    final drawn = response.drawn.length;
    final robo = drawn > 0 ? ' tras robar $drawn' : '';
    final card = response.card;
    if (!response.responded || card == null) {
      message = 'La CPU no tiene ese palo$robo y se lleva tu carta.';
      notifyListeners();
      if (!await _pause(1100)) return;
      await _finishTrick();
      return;
    }
    message = 'La CPU responde con ${card.nombre}$robo.';
    if (!await _landOnSlot('cpu', card, Anchor.cpuHand)) return;
    if (!await _pause(350)) return;
    await _finishTrick();
  }

  Future<void> _finishTrick() async {
    final summary = engine.resolveTrick();
    if (!summary.leadTaken) {
      winnerSlot = summary.winner == 'Jugador' ? 'player' : 'cpu';
    }
    message = switch ((summary.leadTaken, summary.winner)) {
      (false, 'Jugador') => 'Ganas la baza.',
      (false, _) => 'Gana la baza la CPU.',
      (true, 'Jugador') => 'La CPU no pudo responder: conservas la salida.',
      (true, _) => 'No pudiste responder: la CPU conserva la salida.',
    };
    notifyListeners();
    if (!await _pause(1000)) return;
    engine.clearTable();
    await _beginTrick();
  }

  Future<void> drawCard() async {
    if (!canDraw) return;
    HapticFeedback.selectionClick();
    busy = true;
    notifyListeners();
    if (!await _fly(null, Anchor.deck, Anchor.hand)) return;

    final card = engine.drawOneForPlayerResponse();
    final suit = state.tableCpu?.palo ?? '';
    busy = false;
    if (card.palo == suit) {
      message = 'Robas ${card.nombre}. Ya puedes responder.';
    } else if (engine.playerMustTakeLead) {
      message =
          'Robas ${card.nombre}. Mazo agotado sin $suit: te llevas la carta.';
    } else {
      message = 'Robas ${card.nombre}. Sigue robando hasta encontrar $suit.';
    }
    _saveGame();
    notifyListeners();
  }

  Future<void> takeCard() async {
    if (!mustTake) return;
    final card = engine.playerCannotRespondTakeLead();
    busy = true;
    message = 'Te llevas ${card.nombre}.';
    notifyListeners();
    if (!await _pause(800)) return;
    await _finishTrick();
  }

  void suggest() {
    if (!waitingForCard) return;
    hintIndex = engine.suggestPlayerMove();
    final index = hintIndex;
    if (index != null) {
      message = 'Sugerencia: ${state.playerHand[index].nombre}.';
    }
    notifyListeners();
  }
}
