import 'package:flutter/material.dart' hide Card;

import '../engine/engine.dart';
import '../engine/models.dart';
import 'theme.dart';

const _suits = {
  'Espadas': 'swords',
  'Bastos': 'clubs',
  'Copas': 'cups',
  'Oros': 'coins',
};
const _ranks = {
  'As': 1,
  '2': 2,
  '3': 3,
  '4': 4,
  '5': 5,
  '6': 6,
  '7': 7,
  'Sota': 10,
  'Caballo': 11,
  'Rey': 12,
};

/// Ruta de la imagen de una carta, o del reverso si `card` es null.
String cardAsset(Card? card) {
  if (card == null) return 'assets/cards/card_back.webp';
  final rank = _ranks[card.valor]!.toString().padLeft(2, '0');
  return 'assets/cards/card_${_suits[card.palo]}_$rank.webp';
}

/// Carga la baraja entera en memoria para que ninguna carta aparezca con retraso.
Future<void> precacheCards(BuildContext context) => Future.wait([
  for (final card in <Card?>[null, ...GameEngine.buildDeck()])
    precacheImage(AssetImage(cardAsset(card)), context),
]);

class CardView extends StatelessWidget {
  const CardView({
    super.key,
    required this.card,
    required this.width,
    this.dim = false,
    this.highlight = false,
    this.shadow = true,
  });

  /// Null: se pinta el reverso.
  final Card? card;
  final double width;

  /// Atenuada: no se puede jugar ahora.
  final bool dim;

  /// Borde dorado: sugerida o ganadora de la baza.
  final bool highlight;
  final bool shadow;

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(width * 0.075);
    Widget image = Image.asset(
      cardAsset(card),
      width: width,
      height: width * cardRatio,
      fit: BoxFit.fill,
      filterQuality: FilterQuality.medium,
    );
    if (dim) {
      image = ColorFiltered(
        colorFilter: const ColorFilter.mode(Color(0x80000000), BlendMode.srcATop),
        child: image,
      );
    }
    return Semantics(
      label: card?.nombre ?? 'Carta boca abajo',
      image: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: radius,
          boxShadow: [
            if (highlight)
              const BoxShadow(color: gold, spreadRadius: 3.5)
            else if (shadow)
              const BoxShadow(
                color: Color(0x73000000),
                blurRadius: 6,
                offset: Offset(0, 3),
              ),
          ],
        ),
        child: image,
      ),
    );
  }
}

/// Hueco vacío de la mesa.
class EmptySlot extends StatelessWidget {
  const EmptySlot({super.key, required this.width});

  final double width;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: width,
      height: width * cardRatio,
      decoration: BoxDecoration(
        color: const Color(0x14000000),
        borderRadius: BorderRadius.circular(width * 0.09),
        border: Border.all(color: feltLine, width: 1.5),
      ),
    );
  }
}
