// Partida completa a través de la interfaz, sin pausas ni animaciones.
import 'dart:math';

import 'package:flutter/material.dart' hide Card;
import 'package:flutter_test/flutter_test.dart';
import 'package:quinquis/engine/engine.dart';
import 'package:quinquis/game_controller.dart';
import 'package:quinquis/ui/game_screen.dart';
import 'package:quinquis/ui/home_screen.dart';
import 'package:quinquis/ui/theme.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<GameController> pump(WidgetTester tester, {int seed = 3}) async {
  SharedPreferences.setMockInitialValues({'victories': 2, 'mode': 'agresivo'});
  final controller = GameController(
    engine: GameEngine(rng: Random(seed)),
    animate: false,
  );
  await tester.runAsync(controller.start);
  controller.newMatch();
  await tester.pumpWidget(
    MaterialApp(
      theme: buildTheme(),
      home: GameScreen(controller: controller),
    ),
  );
  return controller;
}

Future<GameController> pumpHome(WidgetTester tester) async {
  SharedPreferences.setMockInitialValues({'victories': 2, 'mode': 'agresivo'});
  final controller = GameController(
    engine: GameEngine(rng: Random(3)),
    animate: false,
  );
  await tester.runAsync(controller.start);
  await tester.pumpWidget(
    MaterialApp(
      theme: buildTheme(),
      home: HomeScreen(controller: controller),
    ),
  );
  return controller;
}

void main() {
  for (final size in const [Size(320, 568), Size(393, 852), Size(1024, 768)]) {
    testWidgets(
      'se juega una partida entera en ${size.width.toInt()}x${size.height.toInt()}',
      (tester) async {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);

        final c = await pump(tester);
        expect(c.mode, 'agresivo');
        expect(find.text('Tú 2 · CPU 0 · Empates 0'), findsOneWidget);
        expect(find.byType(Scrollable), findsNothing);

        for (var i = 0; i < 400 && c.state.matchResult == null; i++) {
          if (c.canDraw) {
            await tester.tap(find.byKey(const Key('draw')));
          } else if (c.mustTake) {
            await tester.tap(find.byKey(const Key('take')));
          } else {
            expect(c.waitingForCard, isTrue);
            await tester.tap(find.byKey(const Key('hint')));
            await tester.pump();
            final card = c.state.playerHand[c.hintIndex!];
            final finder = find.byKey(Key('hand-$card'));
            // Las cartas se solapan: de cada una asoma la franja izquierda.
            await tester.tapAt(tester.getTopLeft(finder) + const Offset(8, 40));
          }
          // Las jugadas encadenadas del controlador son microtareas.
          await tester.runAsync(() => Future<void>.delayed(Duration.zero));
          await tester.pump(const Duration(milliseconds: 300));
        }

        expect(c.state.matchResult, isNotNull);
        expect(find.byKey(const Key('result')), findsOneWidget);
        await tester.tap(find.byKey(const Key('again')));
        await tester.pump();
        expect(c.state.matchResult, isNull);
        expect(find.byKey(const Key('result')), findsNothing);
      },
    );
  }

  testWidgets('del inicio se elige dificultad, se juega y se vuelve al menú', (
    tester,
  ) async {
    final c = await pumpHome(tester);
    expect(find.text('Victorias'), findsOneWidget);
    expect(find.byKey(const Key('continue')), findsNothing);
    expect(c.state.playerHand, isEmpty);

    await tester.tap(find.byKey(const Key('play')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('mode-abuelo')));
    await tester.tap(find.byKey(const Key('mode-abuelo')));
    await tester.tap(find.byKey(const Key('start')));
    await tester.pumpAndSettle();
    expect(c.mode, 'abuelo');
    expect(c.engine.cpuMode, 'abuelo');
    expect(find.byType(GameScreen), findsOneWidget);

    // Con la partida empezada, el menú ofrece continuarla.
    c.state.history.addAll(['a', 'b']);
    c.notifyListeners();
    await tester.tap(find.byKey(const Key('menu')));
    await tester.pumpAndSettle();
    expect(find.byType(GameScreen), findsNothing);
    await tester.tap(find.byKey(const Key('continue')));
    await tester.pumpAndSettle();
    expect(find.byType(GameScreen), findsOneWidget);
    await tester.tap(find.byKey(const Key('menu')));
    await tester.pumpAndSettle();

    // Y empezar otra pide confirmación.
    await tester.tap(find.byKey(const Key('play')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('mode-defensivo')));
    await tester.tap(find.byKey(const Key('mode-defensivo')));
    await tester.tap(find.byKey(const Key('start')));
    await tester.pumpAndSettle();
    expect(
      find.text('Hay una partida en curso. ¿Empezar otra?'),
      findsOneWidget,
    );
    expect(c.mode, 'abuelo');
    await tester.tap(find.text('Empezar otra'));
    await tester.pumpAndSettle();
    expect(c.mode, 'defensivo');
    expect(find.byType(GameScreen), findsOneWidget);
  });

  testWidgets('el primer toque levanta la carta y el segundo la juega', (
    tester,
  ) async {
    final c = await pump(tester);
    expect(c.waitingForCard, isTrue);
    final index = c.playableIndexes.first;
    final card = c.state.playerHand[index];
    final finder = find.byKey(Key('hand-$card'));
    final before = tester.getTopLeft(finder).dy;

    await tester.tapAt(tester.getTopLeft(finder) + const Offset(8, 40));
    await tester.pumpAndSettle();
    expect(c.state.playerHand, contains(card));
    expect(tester.getTopLeft(finder).dy, lessThan(before));
    expect(find.textContaining(card.nombre), findsOneWidget);

    await tester.tapAt(tester.getTopLeft(finder) + const Offset(8, 40));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pump(const Duration(milliseconds: 300));
    expect(c.state.playerHand, isNot(contains(card)));
  });

  testWidgets('una mano muy grande cabe entera en pantalla, sin deslizar', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 568);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final c = await pump(tester);
    final st = c.state;
    st.playerHand.addAll(st.deck);
    st.deck.clear();
    c.notifyListeners();
    await tester.pumpAndSettle();
    expect(st.playerHand.length, greaterThan(25));
    expect(find.byType(Scrollable), findsNothing);
    for (final card in st.playerHand) {
      final rect = tester.getRect(find.byKey(Key('hand-$card')));
      expect(rect.left, greaterThanOrEqualTo(0));
      expect(rect.right, lessThanOrEqualTo(320));
      expect(rect.bottom, lessThanOrEqualTo(568));
    }
  });

  test(
    'la partida a medias y quién abre se recuperan al reabrir la app',
    () async {
      SharedPreferences.setMockInitialValues({});
      final first = GameController(
        engine: GameEngine(rng: Random(11)),
        animate: false,
      );
      await first.start();
      first.newMatch();
      // Varias jugadas del jugador siguiendo la sugerencia, robando si hace falta.
      for (var i = 0; i < 5 && first.state.matchResult == null; i++) {
        if (first.canDraw) {
          await first.drawCard();
        } else if (first.mustTake) {
          await first.takeCard();
        } else {
          await first.playCard(first.engine.suggestPlayerMove()!);
        }
      }
      expect(first.state.matchResult, isNull);
      first.engine.playerStartsNext = false;
      first.resetScore();

      final again = GameController(animate: false);
      await again.start();
      expect(again.state.playerHand, first.state.playerHand);
      expect(again.state.cpuHand, first.state.cpuHand);
      expect(again.state.deck, first.state.deck);
      expect(again.state.discard, first.state.discard);
      expect(again.state.tableCpu, first.state.tableCpu);
      expect(again.state.history, first.state.history);
      expect(again.engine.playerStartsNext, isFalse);
      expect(again.busy, isFalse);
      expect(again.canDraw || again.mustTake || again.waitingForCard, isTrue);

      // Y se puede seguir jugando hasta el final.
      for (var i = 0; i < 400 && again.state.matchResult == null; i++) {
        if (again.canDraw) {
          await again.drawCard();
        } else if (again.mustTake) {
          await again.takeCard();
        } else {
          await again.playCard(again.engine.suggestPlayerMove()!);
        }
      }
      expect(again.state.matchResult, isNotNull);

      // Terminada la partida ya no hay nada que recuperar: empieza una nueva.
      final fresh = GameController(animate: false);
      await fresh.start();
      expect(fresh.inProgress, isFalse);
      expect(fresh.state.playerHand, isEmpty);
    },
  );

  test('una partida guardada corrupta se descarta', () async {
    SharedPreferences.setMockInitialValues({
      'game':
          '{"mode":"normal","player":["As-Oros","As-Oros"],"cpu":[],"deck":[],"discard":[],"lead":null,"history":[]}',
    });
    final c = GameController(animate: false);
    await c.start();
    expect(c.inProgress, isFalse);
    c.newMatch();
    expect(c.state.playerHand.length, 4);
    expect(
      c.state.deck.length +
          c.state.cpuHand.length +
          (c.state.tableCpu == null ? 0 : 1),
      36,
    );
  });
}
