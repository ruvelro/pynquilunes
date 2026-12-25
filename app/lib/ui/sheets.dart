import 'package:flutter/material.dart';

import '../game_controller.dart';
import 'theme.dart';

const _rules = <(String, List<String>)>[
  ('Objetivo', ['Quedarte sin cartas antes que la CPU.']),
  (
    'Cada baza',
    [
      'Quien tiene la salida juega una carta.',
      'El otro debe responder con el mismo palo.',
      'Si no lo tienes, robas del mazo hasta que salga.',
      'Si el mazo se acaba, te llevas la carta de salida.',
      'Gana la carta más fuerte y su dueño sale después.',
      'Abre cada partida quien ganó la anterior.',
    ],
  ),
  (
    'Fuerza de las cartas',
    [
      'Espadas y Bastos: As < 2 … 7 < Sota < Caballo < Rey',
      'Copas y Oros: Rey < Caballo < Sota < 7 … 2 < As',
    ],
  ),
  (
    'Cómo se juega',
    [
      'Toca una carta para levantarla y verla entera.',
      'Vuelve a tocarla para jugarla.',
      'Las cartas atenuadas no se pueden jugar en esa baza.',
      'Toca el mazo o «Robar carta» cuando no tengas el palo.',
      'Con muchas cartas, la mano se reparte en dos filas.',
    ],
  ),
];

/// Pide confirmación si hay una partida a medias. Devuelve true si se puede seguir.
Future<bool> _confirmAbandon(
  BuildContext context,
  GameController controller,
) async {
  if (!controller.inProgress) return true;
  final ok = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Nueva partida'),
      content: const Text('Hay una partida en curso. ¿Empezar otra?'),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: const Text('Seguir jugando'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, true),
          child: const Text('Empezar otra'),
        ),
      ],
    ),
  );
  return ok ?? false;
}

/// Empieza una partida en `mode`, avisando antes si hay otra a medias.
/// Devuelve true si se empezó.
Future<bool> requestNewMatch(
  BuildContext context,
  GameController controller, {
  String? mode,
}) async {
  if (!await _confirmAbandon(context, controller)) return false;
  controller.newMatch(newMode: mode);
  return true;
}

/// Historial de la partida y reglas del juego.
Future<void> showInfoSheet(
  BuildContext context,
  GameController controller, {
  int tab = 0,
}) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (context) => FractionallySizedBox(
      heightFactor: 0.82,
      child: DefaultTabController(
        length: 2,
        initialIndex: tab,
        child: Column(
          children: [
            const TabBar(
              labelColor: gold,
              unselectedLabelColor: muted,
              indicatorColor: gold,
              dividerColor: panelSoft,
              labelStyle: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
              tabs: [
                Tab(text: 'Historial'),
                Tab(text: 'Reglas'),
              ],
            ),
            Expanded(
              child: TabBarView(
                children: [
                  _History(lines: controller.state.history),
                  const _Rules(),
                ],
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class _History extends StatelessWidget {
  const _History({required this.lines});

  final List<String> lines;

  @override
  Widget build(BuildContext context) {
    if (lines.isEmpty) {
      return const Center(
        child: Text(
          'Todavía no se ha jugado ninguna carta.',
          style: TextStyle(fontSize: 15, color: muted),
        ),
      );
    }
    const prefix = 'Resultado de baza: ';
    // Lo último arriba: es lo que se quiere consultar.
    final recent = lines.reversed.toList();
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(20, 14, 20, 24),
      itemCount: recent.length,
      itemBuilder: (context, i) {
        final line = recent[i].replaceAll('-', ' de ');
        final result = line.startsWith(prefix);
        return Padding(
          padding: EdgeInsets.only(top: result && i > 0 ? 12 : 0, bottom: 5),
          child: Text(
            result ? line.substring(prefix.length) : line,
            style: TextStyle(
              fontSize: 15,
              height: 1.3,
              color: result ? gold : textColor,
              fontWeight: result ? FontWeight.w700 : FontWeight.w400,
            ),
          ),
        );
      },
    );
  }
}

class _Rules extends StatelessWidget {
  const _Rules();

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
      children: [
        for (final (title, lines) in _rules) ...[
          Text(
            title,
            style: const TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.w800,
              color: gold,
            ),
          ),
          const SizedBox(height: 6),
          for (final line in lines)
            Padding(
              padding: const EdgeInsets.only(bottom: 5),
              child: Text(
                '•  $line',
                style: const TextStyle(
                  fontSize: 15,
                  height: 1.3,
                  color: textColor,
                ),
              ),
            ),
          const SizedBox(height: 16),
        ],
      ],
    );
  }
}

/// Más opciones: poner el marcador a cero y créditos de la baraja.
Future<void> showOptionsSheet(BuildContext context, GameController controller) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    builder: (context) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Más opciones',
              style: TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.w800,
                color: textColor,
              ),
            ),
            const SizedBox(height: 14),
            OutlinedButton(
              key: const Key('reset-score'),
              style: OutlinedButton.styleFrom(
                foregroundColor: textColor,
                side: const BorderSide(color: feltLine),
                minimumSize: const Size(0, 44),
              ),
              onPressed: () async {
                final ok = await showDialog<bool>(
                  context: context,
                  builder: (context) => AlertDialog(
                    title: const Text('Poner el marcador a cero'),
                    content: const Text(
                      'Se borran las victorias, derrotas y empates guardados.',
                    ),
                    actions: [
                      TextButton(
                        onPressed: () => Navigator.pop(context, false),
                        child: const Text('Cancelar'),
                      ),
                      FilledButton(
                        onPressed: () => Navigator.pop(context, true),
                        child: const Text('Borrar'),
                      ),
                    ],
                  ),
                );
                if (ok ?? false) controller.resetScore();
              },
              child: const Text('Poner el marcador a cero'),
            ),
            const SizedBox(height: 20),
            const Text(
              'Baraja española de Basquetteur (Wikimedia Commons), '
              'con licencia CC BY-SA 3.0.',
              style: TextStyle(fontSize: 13, height: 1.3, color: muted),
            ),
          ],
        ),
      ),
    ),
  );
}
