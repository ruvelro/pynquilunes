// Port de `tests/test_engine.py`: el motor Dart debe comportarse como el de Python.
import 'dart:math';

import 'package:flutter_test/flutter_test.dart';
import 'package:quinquis/engine/engine.dart';
import 'package:quinquis/engine/models.dart';

GameEngine makeEngine({
  String mode = 'normal',
  List<Card> player = const [],
  List<Card> cpu = const [],
  List<Card> deck = const [],
  bool playerTurn = true,
}) {
  final engine = GameEngine(rng: Random(1));
  engine.newMatch(mode: mode, playerStarts: playerTurn);
  engine.state
    ..playerHand = [...player]
    ..cpuHand = [...cpu]
    ..deck = [...deck];
  return engine;
}

List<Card> othersOfSuit(String suit, String kept) => [
  for (final c in GameEngine.buildDeck())
    if (c.palo == suit && c.valor != kept) c,
];

List<Card> restOfDeck(List<Card> used) => [
  for (final c in GameEngine.buildDeck())
    if (!used.contains(c)) c,
];

void leadAsPlayer(GameEngine engine, Card card) {
  engine.state.playerHand.add(card);
  engine.leadByPlayer(engine.state.playerHand.length - 1);
}

Matcher gameError([String? containing]) => throwsA(
  isA<GameError>().having(
    (e) => e.message,
    'message',
    containing == null ? anything : contains(containing),
  ),
);

/// Juega una baza entera con el jugador siguiendo siempre la sugerencia.
void playTrick(GameEngine engine) {
  if (engine.state.turnPlayer) {
    engine.leadByPlayer(engine.suggestPlayerMove()!);
    engine.respondByCpu();
  } else {
    engine.leadByCpu();
    while (engine.playerCanDrawForResponse) {
      engine.drawOneForPlayerResponse();
    }
    if (engine.playerMustTakeLead) {
      engine.playerCannotRespondTakeLead();
    } else {
      engine.respondByPlayer(engine.suggestPlayerMove()!);
    }
  }
  engine.resolveTrick();
  engine.clearTable();
}

void main() {
  group('preparación', () {
    test('reparte cuatro cartas a cada uno de una baraja de cuarenta', () {
      final engine = GameEngine(rng: Random(7))..newMatch();
      final st = engine.state;
      expect(
        [st.playerHand.length, st.cpuHand.length, st.deck.length],
        [4, 4, 32],
      );
      expect({...st.playerHand, ...st.cpuHand, ...st.deck}.length, 40);
    });

    test('facil es un alias de defensivo', () {
      final engine = GameEngine()..newMatch(mode: 'facil');
      expect(engine.cpuMode, 'defensivo');
      expect(normalizeMode('abuelo'), 'abuelo');
      expect(() => normalizeMode('imposible'), throwsArgumentError);
    });

    test('la fuerza se invierte en Copas y Oros', () {
      expect(
        const Card('Rey', 'Espadas').strength,
        greaterThan(const Card('As', 'Espadas').strength),
      );
      expect(
        const Card('As', 'Oros').strength,
        greaterThan(const Card('Rey', 'Oros').strength),
      );
    });
  });

  group('respuesta de la CPU', () {
    test('suelta la más floja del palo si no puede ganar', () {
      final engine = makeEngine(
        cpu: const [Card('3', 'Copas'), Card('Caballo', 'Copas')],
      );
      leadAsPlayer(engine, const Card('As', 'Copas'));
      final r = engine.respondByCpu();
      expect(r.responded, isTrue);
      expect(r.card, const Card('Caballo', 'Copas'));
    });

    test('gana con lo justo cuando puede', () {
      final engine = makeEngine(
        cpu: const [Card('As', 'Copas'), Card('Sota', 'Copas')],
      );
      leadAsPlayer(engine, const Card('Caballo', 'Copas'));
      expect(engine.respondByCpu().card, const Card('Sota', 'Copas'));
    });

    test('agresivo responde con la más alta que gana', () {
      final engine = makeEngine(
        mode: 'agresivo',
        cpu: const [
          Card('Sota', 'Copas'),
          Card('As', 'Copas'),
          Card('3', 'Copas'),
        ],
        deck: const [Card('4', 'Oros')],
      );
      leadAsPlayer(engine, const Card('Caballo', 'Copas'));
      expect(engine.respondByCpu().card, const Card('As', 'Copas'));
    });

    test('roba hasta encontrar el palo y se queda lo robado', () {
      final engine = makeEngine(
        cpu: const [Card('Rey', 'Bastos')],
        // Se roba por el final: Espadas, Bastos, Oros, Oros y por fin As de Copas.
        deck: const [
          Card('As', 'Copas'),
          Card('4', 'Oros'),
          Card('6', 'Oros'),
          Card('4', 'Bastos'),
          Card('As', 'Espadas'),
        ],
      );
      leadAsPlayer(engine, const Card('2', 'Copas'));
      final r = engine.respondByCpu();

      expect(r.responded, isTrue);
      expect(r.card, const Card('As', 'Copas'));
      expect(r.drawn.length, 5);
      expect(engine.state.cpuHand, const [
        Card('Rey', 'Bastos'),
        Card('As', 'Espadas'),
        Card('4', 'Bastos'),
        Card('6', 'Oros'),
        Card('4', 'Oros'),
      ]);
      expect(engine.resolveTrick().winner, 'CPU');
    });

    test('quien sale conserva el turno si la CPU no puede responder', () {
      final engine = makeEngine(
        player: const [Card('7', 'Espadas'), Card('2', 'Oros')],
        cpu: const [Card('As', 'Copas')],
      );
      engine.leadByPlayer(0);
      final r = engine.respondByCpu();

      expect(r.card, isNull);
      expect(r.responded, isFalse);
      expect(engine.state.cpuHand, contains(const Card('7', 'Espadas')));
      final summary = engine.resolveTrick();
      expect(summary.winner, 'Jugador');
      expect(summary.leadTaken, isTrue);
      expect(engine.state.turnPlayer, isTrue);
      expect(engine.state.discard, isEmpty);
    });
  });

  group('salida de la CPU', () {
    test('defensivo sale con la más floja', () {
      final engine = makeEngine(
        mode: 'defensivo',
        cpu: const [
          Card('As', 'Copas'),
          Card('Rey', 'Copas'),
          Card('7', 'Espadas'),
        ],
        playerTurn: false,
      );
      expect(engine.leadByCpu(), const Card('Rey', 'Copas'));
    });

    test('normal sale con la más fuerte', () {
      final engine = makeEngine(
        cpu: const [
          Card('2', 'Copas'),
          Card('Rey', 'Copas'),
          Card('7', 'Espadas'),
        ],
        deck: const [Card('4', 'Oros')],
        playerTurn: false,
      );
      expect(engine.leadByCpu(), const Card('2', 'Copas'));
    });

    test('agresivo cuenta cartas y sale por un palo que nadie más puede tener', () {
      // Todos los demás Bastos están en el descarte: el jugador no puede tenerlos, así
      // que robará el mazo entero y se llevará la carta. La CPU no ve su mano: lo deduce.
      final engine = makeEngine(
        mode: 'agresivo',
        cpu: const [Card('Rey', 'Espadas'), Card('3', 'Bastos')],
        player: const [Card('4', 'Oros'), Card('6', 'Copas')],
        deck: const [Card('5', 'Oros'), Card('2', 'Copas')],
        playerTurn: false,
      );
      engine.state.discard = othersOfSuit('Bastos', '3');
      expect(engine.leadByCpu(), const Card('3', 'Bastos'));
    });

    // Mazo vacío y el resto de la baraja en el descarte: contando se sabe qué tiene el
    // jugador. Salir primero con el 2 de Espadas perdería la salida.
    const endCpu = [
      Card('2', 'Espadas'),
      Card('Rey', 'Espadas'),
      Card('Rey', 'Oros'),
    ];
    const endPlayer = [Card('5', 'Espadas'), Card('6', 'Espadas')];

    for (final mode in ['normal', 'agresivo']) {
      test('$mode calcula el final sin ver la mano del jugador', () {
        final engine = makeEngine(
          mode: mode,
          cpu: endCpu,
          player: endPlayer,
          playerTurn: false,
        );
        engine.state.discard = restOfDeck([...endCpu, ...endPlayer]);
        expect(engine.leadByCpu(), isNot(const Card('2', 'Espadas')));
      });
    }

    test('defensivo no calcula el final', () {
      final engine = makeEngine(
        mode: 'defensivo',
        cpu: endCpu,
        player: endPlayer,
        playerTurn: false,
      );
      engine.state.discard = restOfDeck([...endCpu, ...endPlayer]);
      // Su carta más floja, sin más.
      expect(engine.leadByCpu(), const Card('Rey', 'Oros'));
    });
  });

  group('modo abuelo', () {
    test('sale por un palo que el jugador no tiene', () {
      final engine = makeEngine(
        mode: 'abuelo',
        cpu: const [
          Card('Rey', 'Espadas'),
          Card('4', 'Oros'),
          Card('Sota', 'Copas'),
        ],
        player: const [
          Card('As', 'Espadas'),
          Card('2', 'Espadas'),
          Card('7', 'Copas'),
        ],
        deck: const [Card('5', 'Oros'), Card('3', 'Bastos'), Card('6', 'Bastos')],
        playerTurn: false,
      );
      expect(engine.leadByCpu(), const Card('4', 'Oros'));
    });

    test('con dos cartas juega primero la imbatible', () {
      final engine = makeEngine(
        mode: 'abuelo',
        cpu: const [Card('Rey', 'Espadas'), Card('3', 'Oros')],
        player: const [
          Card('As', 'Espadas'),
          Card('2', 'Oros'),
          Card('7', 'Copas'),
        ],
        deck: const [Card('5', 'Bastos')],
        playerTurn: false,
      );
      expect(engine.leadByCpu(), const Card('Rey', 'Espadas'));
    });

    test('la búsqueda de final de partida encuentra la línea ganadora', () {
      // Mazo vacío. Salir por Oros (el jugador no tiene) le endosa la carta y conserva
      // la salida; después el Rey de Espadas es imbatible. Salir con el 2 de Espadas
      // perdería la salida.
      final engine = makeEngine(
        mode: 'abuelo',
        cpu: const [
          Card('2', 'Espadas'),
          Card('Rey', 'Espadas'),
          Card('Rey', 'Oros'),
        ],
        player: const [Card('5', 'Espadas'), Card('6', 'Espadas')],
        playerTurn: false,
      );
      expect(engine.leadByCpu(), isNot(const Card('2', 'Espadas')));
    });

    test('es el modo más difícil', () {
      int cpuWins(String mode) {
        var wins = 0;
        for (var seed = 0; seed < 200; seed++) {
          final engine = GameEngine(rng: Random(seed))
            ..newMatch(mode: mode, playerStarts: seed.isEven);
          while (engine.checkMatchEnd() == null) {
            playTrick(engine);
          }
          if (engine.state.matchResult == Winner.cpu) wins++;
        }
        return wins;
      }

      expect(cpuWins('abuelo'), greaterThan(cpuWins('normal') + 20));
    });
  });

  for (final mode in cpuModes.keys) {
    test('las partidas en $mode terminan sin perder ni duplicar cartas', () {
      for (var seed = 0; seed < 60; seed++) {
        final engine = GameEngine(rng: Random(seed))
          ..newMatch(mode: mode, playerStarts: seed.isEven);
        final st = engine.state;
        for (var i = 0; i < 400 && engine.checkMatchEnd() == null; i++) {
          final cards = [
            ...st.playerHand,
            ...st.cpuHand,
            ...st.deck,
            ...st.discard,
          ];
          expect(cards.length, 40);
          expect(cards.toSet().length, 40);
          playTrick(engine);
        }
        expect(st.matchResult, isNotNull);
      }
    });
  }

  group('respuesta del jugador', () {
    test('debe seguir el palo', () {
      final engine = makeEngine(
        player: const [Card('As', 'Copas'), Card('4', 'Oros')],
        cpu: const [Card('Rey', 'Copas')],
        playerTurn: false,
      );
      engine.leadByCpu();
      expect(() => engine.respondByPlayer(1), gameError('palo Copas'));
      expect(engine.respondByPlayer(0), const Card('As', 'Copas'));
    });

    test('roba de una en una hasta que sale el palo', () {
      final engine = makeEngine(
        player: const [Card('4', 'Oros')],
        cpu: const [Card('Rey', 'Copas')],
        deck: const [Card('2', 'Copas'), Card('5', 'Bastos')],
        playerTurn: false,
      );
      engine.leadByCpu();
      expect(engine.playerMustDrawForResponse, isTrue);
      expect(engine.playerCanDrawForResponse, isTrue);
      expect(() => engine.respondByPlayer(0), gameError('robar'));
      expect(engine.playerCannotRespondTakeLead, gameError());

      expect(engine.drawOneForPlayerResponse(), const Card('5', 'Bastos'));
      expect(engine.drawOneForPlayerResponse(), const Card('2', 'Copas'));
      expect(engine.playerMustDrawForResponse, isFalse);
      expect(engine.drawOneForPlayerResponse, gameError('Ya tienes'));

      expect(engine.suggestPlayerMove(), 2);
      engine.respondByPlayer(2);
      expect(engine.resolveTrick().winner, 'Jugador');
    });

    test('se lleva la carta de salida cuando se acaba el mazo', () {
      final engine = makeEngine(
        mode: 'defensivo',
        player: const [Card('4', 'Oros')],
        cpu: const [Card('Rey', 'Copas'), Card('3', 'Espadas')],
        deck: const [Card('5', 'Bastos')],
        playerTurn: false,
      );
      final lead = engine.leadByCpu();
      engine.drawOneForPlayerResponse();
      expect(engine.playerMustTakeLead, isTrue);
      expect(engine.playerCannotRespondTakeLead(), lead);
      expect(engine.state.playerHand, contains(lead));
      expect(engine.playerCannotRespondTakeLead, gameError());

      final summary = engine.resolveTrick();
      expect(summary.winner, 'CPU');
      expect(summary.leadTaken, isTrue);
      expect(engine.state.turnPlayer, isFalse);
    });

    test('la sugerencia cuenta cartas al salir y responde con lo justo', () {
      // Los demás Bastos ya han salido: la CPU no puede tenerlos y se llevará la carta.
      var engine = makeEngine(
        player: const [
          Card('Rey', 'Espadas'),
          Card('3', 'Bastos'),
          Card('As', 'Oros'),
        ],
        cpu: const [Card('4', 'Oros'), Card('6', 'Copas')],
        deck: const [Card('5', 'Oros'), Card('2', 'Copas')],
      );
      engine.state.discard = othersOfSuit('Bastos', '3');
      expect(engine.suggestPlayerMove(), 1);

      engine = makeEngine(
        player: const [
          Card('As', 'Copas'),
          Card('3', 'Copas'),
          Card('7', 'Copas'),
        ],
        cpu: const [Card('5', 'Copas')],
        deck: const [Card('4', 'Oros')],
        playerTurn: false,
      );
      engine.leadByCpu();
      expect(engine.suggestPlayerMove(), 1);
    });

    test('la sugerencia calcula el final a partir del descarte', () {
      const player = [
        Card('2', 'Espadas'),
        Card('Rey', 'Espadas'),
        Card('Rey', 'Oros'),
      ];
      const cpu = [Card('5', 'Espadas'), Card('6', 'Espadas')];
      final engine = makeEngine(player: player, cpu: cpu);
      engine.state.discard = restOfDeck([...cpu, ...player]);
      // Salir con el 2 de Espadas perdería la salida.
      expect(engine.suggestPlayerMove(), isNot(0));
    });

    test('la sugerencia no depende de la mano de la CPU', () {
      int? suggestion(List<Card> cpu, List<Card> deck) => makeEngine(
        player: const [
          Card('Rey', 'Espadas'),
          Card('3', 'Bastos'),
          Card('As', 'Oros'),
        ],
        cpu: cpu,
        deck: deck,
      ).suggestPlayerMove();

      const a = [Card('4', 'Oros'), Card('6', 'Copas')];
      const b = [Card('5', 'Bastos'), Card('2', 'Espadas')];
      expect(suggestion(a, b), suggestion(b, a));
    });
  });

  group('turnos y cierre', () {
    test('valida turnos y fases', () {
      final engine = makeEngine(
        player: const [Card('7', 'Espadas'), Card('2', 'Oros')],
        cpu: const [Card('As', 'Espadas'), Card('3', 'Oros')],
      );
      expect(engine.leadByCpu, gameError());
      expect(engine.respondByCpu, gameError());
      expect(engine.resolveTrick, gameError());
      expect(() => engine.leadByPlayer(9), gameError());

      engine.leadByPlayer(0);
      expect(() => engine.leadByPlayer(0), gameError());
      expect(engine.resolveTrick, gameError('respuesta'));
      engine.respondByCpu();
      engine.resolveTrick();
      expect(engine.resolveTrick, gameError());
      expect(engine.state.discard, const [
        Card('7', 'Espadas'),
        Card('As', 'Espadas'),
      ]);
    });

    test('el final se decide entre bazas y se cuenta una sola vez', () {
      final engine = makeEngine(
        player: const [Card('7', 'Espadas')],
        cpu: const [Card('As', 'Espadas'), Card('3', 'Oros')],
      );
      engine.leadByPlayer(0);
      expect(engine.checkMatchEnd(), isNull); // la baza sigue en la mesa
      engine.respondByCpu();
      engine.resolveTrick();
      engine.clearTable();

      expect(engine.checkMatchEnd(), Winner.jugador);
      expect(engine.checkMatchEnd(), Winner.jugador);
      expect(engine.state.victories, 1);
      expect(() => engine.leadByPlayer(0), gameError('terminado'));
    });

    test('quedarse los dos sin cartas es empate', () {
      final engine = makeEngine(
        player: const [Card('7', 'Espadas')],
        cpu: const [Card('As', 'Espadas')],
      );
      engine.leadByPlayer(0);
      engine.respondByCpu();
      engine.resolveTrick();
      engine.clearTable();
      expect(engine.checkMatchEnd(), Winner.empate);
      expect(engine.state.draws, 1);
    });

    test('quien gana abre la siguiente partida', () {
      final engine = makeEngine(
        player: const [Card('7', 'Espadas'), Card('2', 'Oros')],
        cpu: const [Card('As', 'Copas')],
        playerTurn: false,
      );
      engine.leadByCpu();
      engine.playerCannotRespondTakeLead();
      engine.resolveTrick();
      engine.clearTable();
      expect(engine.checkMatchEnd(), Winner.cpu);

      engine.newMatch();
      expect(engine.state.turnPlayer, isFalse);
      engine.newMatch(playerStarts: true);
      expect(engine.state.turnPlayer, isTrue);
    });
  });
}
