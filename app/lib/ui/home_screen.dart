import 'package:flutter/material.dart';

import '../engine/models.dart';
import '../game_controller.dart';
import 'game_screen.dart';
import 'sheets.dart';
import 'theme.dart';

String _title(String mode) => mode[0].toUpperCase() + mode.substring(1);

Route<void> _gameRoute(GameController controller) =>
    MaterialPageRoute<void>(builder: (_) => GameScreen(controller: controller));

/// Pantalla de inicio: marcador y accesos a jugar, instrucciones e historial.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.controller});

  final GameController controller;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: ListenableBuilder(
          listenable: controller,
          builder: (context, _) {
            final st = controller.state;
            return Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(24, 16, 24, 24),
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 420),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'Quinquis',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 44,
                          fontWeight: FontWeight.w800,
                          color: gold,
                          height: 1.1,
                        ),
                      ),
                      const SizedBox(height: 4),
                      const Text(
                        'Baraja española contra la máquina',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 15, color: muted),
                      ),
                      const SizedBox(height: 28),
                      Row(
                        key: const Key('score'),
                        children: [
                          _Stat(value: st.victories, label: 'Victorias'),
                          const SizedBox(width: 8),
                          _Stat(value: st.defeats, label: 'Derrotas'),
                          const SizedBox(width: 8),
                          _Stat(value: st.draws, label: 'Empates'),
                        ],
                      ),
                      const SizedBox(height: 28),
                      FilledButton.icon(
                        key: const Key('play'),
                        style: FilledButton.styleFrom(
                          minimumSize: const Size(0, 54),
                          textStyle: const TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        onPressed: () => Navigator.push(
                          context,
                          MaterialPageRoute<void>(
                            builder: (_) =>
                                DifficultyScreen(controller: controller),
                          ),
                        ),
                        icon: const Icon(Icons.play_arrow_rounded, size: 26),
                        label: const Text('Jugar'),
                      ),
                      if (controller.inProgress)
                        _MenuButton(
                          key: const Key('continue'),
                          icon: Icons.undo_rounded,
                          label: 'Continuar partida',
                          detail: _title(controller.mode),
                          onTap: () =>
                              Navigator.push(context, _gameRoute(controller)),
                        ),
                      _MenuButton(
                        key: const Key('rules'),
                        icon: Icons.menu_book_outlined,
                        label: 'Instrucciones',
                        onTap: () => showInfoSheet(context, controller, tab: 1),
                      ),
                      _MenuButton(
                        key: const Key('history'),
                        icon: Icons.history,
                        label: 'Historial',
                        onTap: () => showInfoSheet(context, controller),
                      ),
                      _MenuButton(
                        key: const Key('options'),
                        icon: Icons.settings_outlined,
                        label: 'Más opciones',
                        onTap: () => showOptionsSheet(context, controller),
                      ),
                    ],
                  ),
                ),
              ),
            );
          },
        ),
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.value, required this.label});

  final int value;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12),
        decoration: BoxDecoration(
          color: panelSoft,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Column(
          children: [
            Text(
              '$value',
              style: const TextStyle(
                fontSize: 24,
                fontWeight: FontWeight.w800,
                color: textColor,
              ),
            ),
            Text(label, style: const TextStyle(fontSize: 13, color: muted)),
          ],
        ),
      ),
    );
  }
}

class _MenuButton extends StatelessWidget {
  const _MenuButton({
    super.key,
    required this.icon,
    required this.label,
    required this.onTap,
    this.detail,
  });

  final IconData icon;
  final String label;
  final String? detail;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Material(
        color: panelSoft,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            child: Row(
              children: [
                Icon(icon, color: textColor, size: 22),
                const SizedBox(width: 14),
                Expanded(
                  child: Text(
                    label,
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: textColor,
                    ),
                  ),
                ),
                if (detail != null)
                  Text(
                    detail!,
                    style: const TextStyle(fontSize: 14, color: muted),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Elección de dificultad antes de empezar una partida.
class DifficultyScreen extends StatefulWidget {
  const DifficultyScreen({super.key, required this.controller});

  final GameController controller;

  @override
  State<DifficultyScreen> createState() => _DifficultyScreenState();
}

class _DifficultyScreenState extends State<DifficultyScreen> {
  late String _mode = widget.controller.mode;

  Future<void> _start() async {
    final c = widget.controller;
    if (!await requestNewMatch(context, c, mode: _mode) || !mounted) return;
    Navigator.pushReplacement(context, _gameRoute(c));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 460),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Align(
                  alignment: Alignment.centerLeft,
                  child: IconButton(
                    tooltip: 'Volver',
                    icon: const Icon(Icons.arrow_back, color: textColor),
                    onPressed: () => Navigator.pop(context),
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.fromLTRB(24, 4, 24, 2),
                  child: Text(
                    'Elige dificultad',
                    style: TextStyle(
                      fontSize: 26,
                      fontWeight: FontWeight.w800,
                      color: textColor,
                    ),
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 24),
                  child: Text(
                    'De más fácil a más difícil.',
                    style: TextStyle(fontSize: 14, color: muted),
                  ),
                ),
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
                    child: Column(
                      children: [
                        for (final entry in cpuModes.entries)
                          _ModeTile(
                            key: Key('mode-${entry.key}'),
                            title: _title(entry.key),
                            description: entry.value,
                            selected: entry.key == _mode,
                            onTap: () => setState(() => _mode = entry.key),
                          ),
                      ],
                    ),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
                  child: FilledButton(
                    key: const Key('start'),
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(0, 54),
                    ),
                    onPressed: _start,
                    child: const Text('Empezar partida'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ModeTile extends StatelessWidget {
  const _ModeTile({
    super.key,
    required this.title,
    required this.description,
    required this.selected,
    required this.onTap,
  });

  final String title;
  final String description;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Semantics(
        button: true,
        selected: selected,
        child: Material(
          color: panelSoft,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(
              color: selected ? gold : Colors.transparent,
              width: 2,
            ),
          ),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 12, 12),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w700,
                            color: selected ? gold : textColor,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          description,
                          style: const TextStyle(
                            fontSize: 14,
                            height: 1.25,
                            color: muted,
                          ),
                        ),
                      ],
                    ),
                  ),
                  if (selected) const Icon(Icons.check, color: gold),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
