import 'package:flutter/material.dart';

/// Paleta de la mesa, la misma que la versión de escritorio.
const felt = Color(0xFF1B5E3A);
const feltLight = Color(0xFF22704A);
const feltLine = Color(0xFF4A9A72);
const panel = Color(0xFF0F241B);
const panelSoft = Color(0xFF183A2B);
const textColor = Color(0xFFECFDF5);
const muted = Color(0xFFA7C4B5);
const gold = Color(0xFFFBBF24);
const ink = Color(0xFF1C1917);

/// Proporción alto/ancho de la baraja.
const cardRatio = 1.54;

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: felt,
    brightness: Brightness.dark,
  ).copyWith(primary: gold, onPrimary: ink, surface: panel, onSurface: textColor);
  return ThemeData(
    colorScheme: scheme,
    scaffoldBackgroundColor: panel,
    bottomSheetTheme: const BottomSheetThemeData(
      backgroundColor: panel,
      surfaceTintColor: Colors.transparent,
    ),
    dialogTheme: const DialogThemeData(
      backgroundColor: panelSoft,
      surfaceTintColor: Colors.transparent,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: gold,
        foregroundColor: ink,
        minimumSize: const Size(0, 46),
        padding: const EdgeInsets.symmetric(horizontal: 22),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
      ),
    ),
  );
}
