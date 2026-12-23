import 'package:flutter/material.dart';

import '../engine/models.dart';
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
      'Toca una carta de tu mano para jugarla.',
      'Las cartas atenuadas no se pueden jugar en esa baza.',
      'Toca el mazo o «Robar carta» cuando no tengas el palo.',
      'Si tienes muchas cartas, desliza la mano hacia los lados.',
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

Future<void> requestNewMatch(
  BuildContext context,
  GameController controller, {
  String? mode,
}) async {
  if (await _confirmAbandon(context, controller)) {
    controller.newMatch(newMode: mode);
  }
}

/// Selector del modo de la CPU. Cambiarlo empieza una partida nueva.
Future<void> showModeSheet(
  BuildContext context,
  GameController controller,
) async {
  final chosen = await showModalBottomSheet<String>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (context) => SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(12, 0, 12, 8),
              child: Text(
                'Modo de la CPU',
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w800,
                  color: textColor,
                ),
              ),
            ),
            for (final entry in cpuModes.entries)
              ListTile(
                key: Key('mode-${entry.key}'),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(16),
                ),
                selected: entry.key == controller.mode,
                selectedTileColor: panelSoft,
                selectedColor: textColor,
                textColor: textColor,
                title: Text(
                  entry.key[0].toUpperCase() + entry.key.substring(1),
                  style: TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                    color: entry.key == controller.mode ? gold : textColor,
                  ),
                ),
                subtitle: Text(
                  entry.value,
                  style: const TextStyle(fontSize: 14, color: muted),
                ),
                trailing: entry.key == controller.mode
                    ? const Icon(Icons.check, color: gold)
                    : null,
                onTap: () => Navigator.pop(context, entry.key),
              ),
          ],
        ),
      ),
    ),
  );
  if (chosen == null || chosen == controller.mode || !context.mounted) return;
  await requestNewMatch(context, controller, mode: chosen);
}

/// Historial de la partida y reglas del juego.
Future<void> showInfoSheet(BuildContext context, GameController controller) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (context) => FractionallySizedBox(
      heightFactor: 0.82,
      child: DefaultTabController(
        length: 2,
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
                  _Rules(controller: controller),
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
  const _Rules({required this.controller});

  final GameController controller;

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
        Align(
          alignment: Alignment.centerLeft,
          child: OutlinedButton(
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
        ),
        const SizedBox(height: 20),
        const Text(
          'Baraja española de Basquetteur (Wikimedia Commons), '
          'con licencia CC BY-SA 3.0.',
          style: TextStyle(fontSize: 13, height: 1.3, color: muted),
        ),
      ],
    );
  }
}
