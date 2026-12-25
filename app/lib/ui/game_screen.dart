import 'dart:math';

import 'package:flutter/material.dart' hide Card;
import 'package:flutter/services.dart';

import '../engine/models.dart';
import '../game_controller.dart';
import 'card_view.dart';
import 'sheets.dart';
import 'theme.dart';

/// Orden en que se enseñan los palos en la mano.
const _suitOrder = ['Oros', 'Copas', 'Espadas', 'Bastos'];

String _plural(int n) => '$n carta${n == 1 ? '' : 's'}';

class GameScreen extends StatelessWidget {
  const GameScreen({super.key, required this.controller});

  final GameController controller;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: ListenableBuilder(
          listenable: controller,
          builder: (context, _) => Column(
            children: [
              _TopBar(controller: controller),
              Expanded(
                child: ClipRRect(
                  borderRadius: const BorderRadius.vertical(
                    top: Radius.circular(22),
                  ),
                  child: LayoutBuilder(
                    builder: (context, box) =>
                        _Table(controller: controller, size: box.biggest),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ----------------------------------------------------------------- barra

class _TopBar extends StatelessWidget {
  const _TopBar({required this.controller});

  final GameController controller;

  @override
  Widget build(BuildContext context) {
    final st = controller.state;
    final mode = controller.mode;
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 6, 6, 8),
      child: Row(
        children: [
          IconButton(
            key: const Key('menu'),
            tooltip: 'Menú',
            icon: const Icon(Icons.arrow_back, color: textColor),
            onPressed: () => Navigator.pop(context),
          ),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Quinquis',
                  style: TextStyle(
                    fontSize: 21,
                    fontWeight: FontWeight.w800,
                    color: textColor,
                    height: 1.1,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  'Tú ${st.victories} · CPU ${st.defeats} · Empates ${st.draws}',
                  key: const Key('score'),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 13, color: muted),
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 4),
            child: Text(
              mode[0].toUpperCase() + mode.substring(1),
              key: const Key('mode'),
              style: const TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w700,
                color: gold,
              ),
            ),
          ),
          IconButton(
            tooltip: 'Historial y reglas',
            icon: const Icon(Icons.menu_book_outlined, color: textColor),
            onPressed: () => showInfoSheet(context, controller),
          ),
        ],
      ),
    );
  }
}

// ------------------------------------------------------------------ mesa

/// Medidas de la mesa para un tamaño de pantalla.
class _Layout {
  _Layout(Size size, int handCount) : w = size.width, h = size.height {
    // Reparto vertical: rótulos y mensaje ocupan un alto fijo ([_fixed]) y el
    // resto se lo llevan las tres filas de cartas (CPU, mesa y mano).
    cw = min(w / 4.7, (h - _fixed) / (cardRatio * 2.75)).clamp(40.0, 150.0);
    ch = cw * cardRatio;
    sw = cw * 0.5;
    dw = cw * 0.8;
    // La mano crece si sobra alto: son las cartas que hay que leer y tocar.
    final spare = (h - _fixed - cardRatio * 1.5 * cw) / cardRatio;
    final hw1 = min(w / 3.4, max(cw * 1.25, spare * 0.8));
    final hh1 = hw1 * cardRatio;
    // Si en una fila no asoma al menos media carta de cada una, la mano se
    // reparte en dos filas de cartas más pequeñas que ocupan el mismo alto:
    // así cabe siempre entera y la mesa no se mueve.
    final fit = handCount < 2
        ? double.infinity
        : (w - 2 * handMargin - hw1) / (handCount - 1);
    handRows = fit < hw1 * 0.5 ? 2 : 1;
    hw = handRows == 2 ? hw1 / 1.42 : hw1;
    hh = hw * cardRatio;
    lift = hh * 0.14;
    final gap = cw * 0.12;
    // Lo que aún sobre separa la mesa de la CPU y deja aire al mensaje.
    final slack = max(0.0, h - _fixed - cardRatio * (1.5 * cw + hw1));
    cpuY = 30;
    midY = cpuY + sw * cardRatio + 30 + slack * 0.25;
    // Con dos filas, parte del alto que sobre separa más las filas para que
    // de la de arriba asome más carta.
    handH = handRows == 2 ? hh1 + min(slack * 0.6, hh * 0.45) : hh1;
    rowDy = handH - hh;
    handY = h - handH - 16;
    cpuSlotX = w / 2 - cw - gap / 2;
    playerSlotX = w / 2 + gap / 2;
    deckX = max(8, cpuSlotX - gap * 1.5 - dw);
    discardX = min(w - dw - 8, playerSlotX + cw + gap * 1.5);
    sideY = midY + (ch - dw * cardRatio) / 2;
    bannerTop = midY + ch + 26;
    bannerBottom = handY - 30;
  }

  /// Rótulos (132) más el mensaje de tres líneas con su botón (126).
  static const _fixed = 258.0;

  static const handMargin = 12.0;

  final double w, h;

  /// Carta de la mesa, carta pequeña de la CPU, mazo/descarte y carta de la mano.
  late final double cw, ch, sw, dw, hw, hh;

  /// Filas de la mano, separación vertical entre ellas, alto total y lo que
  /// sube la carta elegida.
  late final int handRows;
  late final double rowDy, handH, lift;
  late final double cpuY, midY, handY, sideY;
  late final double cpuSlotX, playerSlotX, deckX, discardX;
  late final double bannerTop, bannerBottom;

  /// Posición y ancho de cada punto entre los que vuelan las cartas.
  (Offset, double) anchor(Anchor a, Offset? start) => switch (a) {
    Anchor.cpuHand => (Offset(w / 2 - sw / 2, cpuY), sw),
    Anchor.deck => (Offset(deckX, sideY), dw),
    Anchor.hand => (start ?? Offset(w / 2 - hw / 2, handY), hw),
    Anchor.cpuSlot => (Offset(cpuSlotX, midY), cw),
    Anchor.playerSlot => (Offset(playerSlotX, midY), cw),
  };
}

class _Table extends StatefulWidget {
  const _Table({required this.controller, required this.size});

  final GameController controller;
  final Size size;

  @override
  State<_Table> createState() => _TableState();
}

class _TableState extends State<_Table> {
  final _tableKey = GlobalKey();

  GameController get c => widget.controller;

  /// Carta de la mano que el jugador ha levantado con un toque.
  Card? _selected;
  int? _lastHint;

  @override
  void initState() {
    super.initState();
    c.viewAttached = true;
  }

  @override
  void dispose() {
    // Sin mesa a la vista nadie termina las animaciones: la partida sigue sin ellas.
    c.viewAttached = false;
    c.flight?.done();
    super.dispose();
  }

  /// Primer toque: la carta se levanta. Segundo toque: se juega.
  void _tapCard(int index, Card card, Card? raised, BuildContext cardContext) {
    if (card == raised) {
      _play(index, cardContext);
    } else {
      HapticFeedback.selectionClick();
      setState(() => _selected = card);
    }
  }

  void _play(int index, BuildContext cardContext) {
    Offset? start;
    final card = cardContext.findRenderObject();
    final table = _tableKey.currentContext?.findRenderObject();
    if (card is RenderBox && table is RenderBox) {
      start = table.globalToLocal(card.localToGlobal(Offset.zero));
    }
    c.playCard(index, start: start);
  }

  @override
  Widget build(BuildContext context) {
    final st = c.state;
    final l = _Layout(widget.size, st.playerHand.length);
    final flight = c.flight;

    final hand = st.playerHand;
    final hint = c.hintIndex;
    if (hint != _lastHint) {
      _lastHint = hint;
      if (hint != null) _selected = null;
    }
    if (_selected != null && !hand.contains(_selected)) _selected = null;
    final raised =
        _selected ?? (hint != null && hint < hand.length ? hand[hint] : null);
    var handLabel = 'Tu mano · ${_plural(hand.length)}';
    if (raised != null) {
      final playable = c.playableIndexes.contains(hand.indexOf(raised));
      handLabel = playable
          ? '${raised.nombre} · toca otra vez para jugarla'
          : c.followingSuit
          ? '${raised.nombre} · no es del palo de salida'
          : raised.nombre;
    }

    return DecoratedBox(
      decoration: const BoxDecoration(
        gradient: RadialGradient(
          radius: 0.95,
          colors: [feltLight, felt],
          stops: [0.35, 1],
        ),
      ),
      child: Stack(
        key: _tableKey,
        clipBehavior: Clip.hardEdge,
        children: [
          // Tocar la mesa baja la carta levantada.
          Positioned.fill(
            child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: () {
                if (_selected != null) setState(() => _selected = null);
              },
            ),
          ),
          // Mano de la CPU, boca abajo.
          _label(
            top: 7,
            left: 0,
            width: l.w,
            text: 'CPU · ${_plural(st.cpuHand.length)}',
            strong: true,
          ),
          ..._cpuHand(l, st.cpuHand.length),

          // Mazo.
          Positioned(
            left: l.deckX,
            top: l.sideY,
            child: _Deck(
              count: st.deck.length,
              width: l.dw,
              active: c.canDraw,
              onTap: c.drawCard,
            ),
          ),
          _label(
            top: l.midY + l.ch + 6,
            left: l.deckX - 20,
            width: l.dw + 40,
            text: st.deck.isEmpty ? 'Mazo vacío' : 'Mazo · ${st.deck.length}',
          ),

          // Descarte.
          Positioned(
            left: l.discardX,
            top: l.sideY,
            child: st.discard.isEmpty
                ? EmptySlot(width: l.dw)
                : CardView(card: st.discard.last, width: l.dw, dim: true),
          ),
          _label(
            top: l.midY + l.ch + 6,
            left: l.discardX - 20,
            width: l.dw + 40,
            text: 'Descarte · ${st.discard.length}',
          ),

          // Cartas en juego.
          for (final (name, x, card, title) in [
            ('cpu', l.cpuSlotX, st.tableCpu, 'CPU'),
            ('player', l.playerSlotX, st.tablePlayer, 'Tú'),
          ]) ...[
            Positioned(
              left: x,
              top: l.midY,
              child:
                  card != null && !c.hiddenSlots.contains(name) && !st.leadTaken
                  ? CardView(
                      key: Key('slot-$name'),
                      card: card,
                      width: l.cw,
                      highlight: c.winnerSlot == name,
                    )
                  : EmptySlot(width: l.cw),
            ),
            _label(
              top: l.midY + l.ch + 6,
              left: x,
              width: l.cw,
              text: title,
              strong: true,
            ),
          ],

          // Mensaje y acción.
          Positioned(
            left: 16,
            right: 16,
            top: l.bannerTop,
            height: max(0, l.bannerBottom - l.bannerTop),
            child: _Banner(controller: c),
          ),

          // Mano del jugador.
          Positioned(
            left: 16,
            right: 16,
            top: l.handY - l.lift - 22,
            child: FittedBox(
              fit: BoxFit.scaleDown,
              alignment: Alignment.centerLeft,
              child: Text(
                handLabel,
                key: const Key('hand-label'),
                maxLines: 1,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                  color: raised != null ? gold : textColor,
                ),
              ),
            ),
          ),
          Positioned(
            left: 0,
            right: 0,
            top: l.handY - l.lift,
            height: l.handH + l.lift + 16,
            child: _Hand(
              controller: c,
              layout: l,
              raised: raised,
              onTap: (index, card, cardContext) =>
                  _tapCard(index, card, raised, cardContext),
            ),
          ),

          if (flight != null) _FlyingCard(flight: flight, layout: l),
          if (c.showResult && st.matchResult != null)
            Positioned.fill(child: _ResultOverlay(controller: c)),
        ],
      ),
    );
  }

  Widget _label({
    required double top,
    required double left,
    required double width,
    required String text,
    bool strong = false,
  }) {
    return Positioned(
      top: top,
      left: left,
      width: width,
      child: Text(
        text,
        textAlign: TextAlign.center,
        maxLines: 1,
        softWrap: false,
        overflow: TextOverflow.visible,
        style: TextStyle(
          fontSize: strong ? 13 : 12,
          fontWeight: strong ? FontWeight.w700 : FontWeight.w400,
          color: strong ? textColor : muted,
        ),
      ),
    );
  }

  List<Widget> _cpuHand(_Layout l, int n) {
    if (n == 0) return const [];
    final step = n == 1 ? 0.0 : min(l.sw * 0.62, (l.w * 0.7 - l.sw) / (n - 1));
    final x0 = l.w / 2 - (step * (n - 1) + l.sw) / 2;
    return [
      for (var i = 0; i < n; i++)
        Positioned(
          left: x0 + step * i,
          top: l.cpuY,
          child: CardView(card: null, width: l.sw),
        ),
    ];
  }
}

class _Deck extends StatelessWidget {
  const _Deck({
    required this.count,
    required this.width,
    required this.active,
    required this.onTap,
  });

  final int count;
  final double width;

  /// Al jugador le toca robar: se resalta y responde al toque.
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    if (count == 0) return EmptySlot(width: width);
    final layers = min(3, count);
    return Semantics(
      button: active,
      label: 'Mazo, $count cartas${active ? '. Robar' : ''}',
      excludeSemantics: true,
      child: GestureDetector(
        key: const Key('deck'),
        behavior: HitTestBehavior.opaque,
        onTap: active ? onTap : null,
        child: Stack(
          clipBehavior: Clip.none,
          children: [
            for (var i = 0; i < layers; i++)
              Transform.translate(
                offset: Offset(
                  -1.5 * (layers - 1 - i),
                  -1.5 * (layers - 1 - i),
                ),
                child: CardView(
                  card: null,
                  width: width,
                  highlight: active && i == 0,
                  shadow: i == 0,
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _Banner extends StatelessWidget {
  const _Banner({required this.controller});

  final GameController controller;

  @override
  Widget build(BuildContext context) {
    final c = controller;
    Widget? action;
    if (c.state.matchResult == null) {
      if (c.canDraw) {
        action = FilledButton.icon(
          key: const Key('draw'),
          onPressed: c.drawCard,
          icon: const Icon(Icons.style_outlined, size: 20),
          label: const Text('Robar carta'),
        );
      } else if (c.mustTake) {
        action = FilledButton(
          key: const Key('take'),
          onPressed: c.takeCard,
          child: const Text('Tomar la carta'),
        );
      } else if (c.waitingForCard) {
        action = TextButton.icon(
          key: const Key('hint'),
          onPressed: c.suggest,
          style: TextButton.styleFrom(
            foregroundColor: textColor,
            backgroundColor: const Color(0x33000000),
            minimumSize: const Size(0, 44),
            padding: const EdgeInsets.symmetric(horizontal: 18),
            textStyle: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w600,
            ),
          ),
          icon: const Icon(Icons.lightbulb_outline, size: 19),
          label: const Text('Sugerencia'),
        );
      }
    }
    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Flexible(
          child: Semantics(
            liveRegion: true,
            child: Text(
              c.message,
              key: const Key('message'),
              textAlign: TextAlign.center,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 17,
                height: 1.25,
                fontWeight: FontWeight.w700,
                color: textColor,
              ),
            ),
          ),
        ),
        const SizedBox(height: 10),
        // El hueco se reserva siempre para que el mensaje no salte.
        SizedBox(height: 46, child: action),
      ],
    );
  }
}

// ------------------------------------------------------------------ mano

class _Hand extends StatelessWidget {
  const _Hand({
    required this.controller,
    required this.layout,
    required this.raised,
    required this.onTap,
  });

  final GameController controller;
  final _Layout layout;

  /// Carta levantada: la elegida por el jugador o la sugerida.
  final Card? raised;
  final void Function(int index, Card card, BuildContext cardContext) onTap;

  @override
  Widget build(BuildContext context) {
    final c = controller;
    final l = layout;
    final hand = c.state.playerHand;
    final n = hand.length;
    if (n == 0) return const SizedBox.shrink();

    // Se enseña ordenada por palo y fuerza; el motor sigue usando sus índices.
    final order = List.generate(n, (i) => i)
      ..sort((a, b) {
        final suit = _suitOrder
            .indexOf(hand[a].palo)
            .compareTo(_suitOrder.indexOf(hand[b].palo));
        return suit != 0 ? suit : hand[a].strength.compareTo(hand[b].strength);
      });
    final playable = c.playableIndexes;

    // La mano cabe siempre entera: una fila o, con muchas cartas, dos.
    final firstRow = l.handRows == 2 ? (n + 1) ~/ 2 : n;
    final cards = <Widget>[];
    Widget? top;
    for (var pos = 0; pos < n; pos++) {
      final row = pos < firstRow ? 0 : 1;
      final k = row == 0 ? firstRow : n - firstRow;
      final col = row == 0 ? pos : pos - firstRow;
      final step = k == 1
          ? 0.0
          : min(l.hw + 6, (l.w - 2 * _Layout.handMargin - l.hw) / (k - 1));
      final x = (l.w - (step * (k - 1) + l.hw)) / 2 + step * col;
      final index = order[pos];
      final card = hand[index];
      final up = card == raised;
      final widget = AnimatedPositioned(
        key: ValueKey(card),
        duration: const Duration(milliseconds: 160),
        curve: Curves.easeOut,
        left: x,
        top: l.lift + row * l.rowDy - (up ? l.lift : 0),
        child: Builder(
          builder: (cardContext) => Semantics(
            button: true,
            selected: up,
            child: GestureDetector(
              key: Key('hand-$card'),
              onTap: () => onTap(index, card, cardContext),
              child: CardView(
                card: card,
                width: l.hw,
                dim: c.followingSuit && !playable.contains(index),
                highlight: up,
              ),
            ),
          ),
        ),
      );
      // La levantada se pinta la última para verse entera sobre las demás.
      if (up) {
        top = widget;
      } else {
        cards.add(widget);
      }
    }
    return Stack(clipBehavior: Clip.none, children: [...cards, ?top]);
  }
}

// ------------------------------------------------------------- animación

class _FlyingCard extends StatelessWidget {
  const _FlyingCard({required this.flight, required this.layout});

  final Flight flight;
  final _Layout layout;

  @override
  Widget build(BuildContext context) {
    final (from, fromW) = layout.anchor(flight.from, flight.start);
    final (to, toW) = layout.anchor(flight.to, null);
    return TweenAnimationBuilder<double>(
      key: ObjectKey(flight),
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 260),
      curve: Curves.easeOutCubic,
      onEnd: flight.done,
      builder: (context, t, _) {
        final pos = Offset.lerp(from, to, t)!;
        return Positioned(
          left: pos.dx,
          top: pos.dy,
          child: IgnorePointer(
            child: CardView(
              card: flight.card,
              width: fromW + (toW - fromW) * t,
            ),
          ),
        );
      },
    );
  }
}

// -------------------------------------------------------------- resultado

class _ResultOverlay extends StatelessWidget {
  const _ResultOverlay({required this.controller});

  final GameController controller;

  @override
  Widget build(BuildContext context) {
    final (title, subtitle) = switch (controller.state.matchResult!) {
      Winner.jugador => (
        '¡Has ganado!',
        'Te quedaste sin cartas antes que la CPU.',
      ),
      Winner.cpu => ('Gana la CPU', 'Se quedó sin cartas antes que tú.'),
      Winner.empate => ('Empate', 'Os quedasteis sin cartas a la vez.'),
    };
    final opener = controller.engine.playerStartsNext ? 'tú' : 'la CPU';
    return ColoredBox(
      color: const Color(0xA504120C),
      child: Center(
        child: Container(
          key: const Key('result'),
          margin: const EdgeInsets.symmetric(horizontal: 28),
          padding: const EdgeInsets.fromLTRB(24, 26, 24, 24),
          constraints: const BoxConstraints(maxWidth: 420),
          decoration: BoxDecoration(
            color: panel,
            borderRadius: BorderRadius.circular(26),
            border: Border.all(color: gold, width: 1.5),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                title,
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 30,
                  fontWeight: FontWeight.w800,
                  color: gold,
                ),
              ),
              const SizedBox(height: 10),
              Text(
                subtitle,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 16, color: textColor),
              ),
              const SizedBox(height: 6),
              Text(
                'La próxima partida la abre $opener.',
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 14, color: muted),
              ),
              const SizedBox(height: 22),
              FilledButton(
                key: const Key('again'),
                onPressed: controller.newMatch,
                child: const Text('Nueva partida'),
              ),
              const SizedBox(height: 6),
              TextButton(
                key: const Key('to-menu'),
                onPressed: () => Navigator.pop(context),
                style: TextButton.styleFrom(foregroundColor: textColor),
                child: const Text('Volver al menú'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
