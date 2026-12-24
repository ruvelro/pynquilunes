/// Cartas y modos de la CPU. Port de `quinquis/models.py`.
library;

const palosEB = ['Espadas', 'Bastos'];
const palosCO = ['Copas', 'Oros'];

const ordenEB = ['As', '2', '3', '4', '5', '6', '7', 'Sota', 'Caballo', 'Rey'];
const ordenCO = ['Rey', 'Caballo', 'Sota', '7', '6', '5', '4', '3', '2', 'As'];

/// Modos de la CPU, de más fácil a más difícil, con su descripción.
///
/// El modo `ia` de la versión de escritorio (otra IA controla a la CPU por MCP)
/// no existe en móvil: necesita un servidor local al que conectarse.
const cpuModes = <String, String>{
  'defensivo':
      'Sale con su carta más floja y gana cada baza con lo justo. No cuenta cartas.',
  'normal':
      'Sale con su carta más fuerte y, cuando se acaba el mazo, calcula el final de la partida.',
  'agresivo':
      'Cuenta las cartas que han salido para salir por donde más daño hace y pelea cada baza.',
  'abuelo':
      'Te ve la mano y cuenta las cartas del mazo: busca dejarte sin palo.',
};

/// `facil` es un alias histórico de `defensivo`.
String normalizeMode(String mode) {
  if (mode == 'facil') return 'defensivo';
  if (!cpuModes.containsKey(mode)) {
    throw ArgumentError('Modo de CPU desconocido: $mode');
  }
  return mode;
}

enum Winner { jugador, cpu, empate }

class Card {
  const Card(this.valor, this.palo);

  final String valor;
  final String palo;

  int get strength =>
      palosEB.contains(palo) ? ordenEB.indexOf(valor) : ordenCO.indexOf(valor);

  /// "Rey de Oros": el nombre que se enseña al jugador.
  String get nombre => '$valor de $palo';

  @override
  String toString() => '$valor-$palo';

  @override
  bool operator ==(Object other) =>
      other is Card && other.valor == valor && other.palo == palo;

  @override
  int get hashCode => Object.hash(valor, palo);
}
