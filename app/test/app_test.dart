// Partida completa a través de la interfaz, sin pausas ni animaciones.
import 'dart:math';

import 'package:flutter/material.dart' hide Card;
import 'package:flutter_test/flutter_test.dart';
import 'package:quinquis/engine/engine.dart';
import 'package:quinquis/game_controller.dart';
import 'package:quinquis/ui/game_screen.dart';
import 'package:quinquis/ui/theme.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<GameController> pump(WidgetTester tester, {int seed = 3}) async {
  SharedPreferences.setMockInitialValues({'victories': 2, 'mode': 'agresivo'});
  final controller = GameController(
    engine: GameEngine(rng: Random(seed)),
    animate: false,
  );
  await tester.runAsync(controller.start);
  await tester.pumpWidget(
    MaterialApp(theme: buildTheme(), home: GameScreen(controller: controller)),
  );
  return controller;
}

void main() {
  for (final size in const [Size(320, 568), Size(393, 852), Size(1024, 768)]) {
    testWidgets('se juega una partida entera en ${size.width.toInt()}x${size.height.toInt()}', (
      tester,
    ) async {
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);

      final c = await pump(tester);
      expect(c.mode, 'agresivo');
      expect(find.text('Tú 2 · CPU 0 · Empates 0'), findsOneWidget);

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
          await tester.ensureVisible(finder);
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
    });
  }

  testWidgets('cambiar de modo con la partida empezada pide confirmación', (
    tester,
  ) async {
    final c = await pump(tester);
    c.state.history.addAll(['a', 'b']);
    await tester.tap(find.byKey(const Key('mode')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('mode-abuelo')));
    await tester.pumpAndSettle();
    expect(find.text('Hay una partida en curso. ¿Empezar otra?'), findsOneWidget);
    expect(c.mode, 'agresivo');
    await tester.tap(find.text('Empezar otra'));
    await tester.pumpAndSettle();
    expect(c.mode, 'abuelo');
    expect(c.engine.cpuMode, 'abuelo');
  });
}
