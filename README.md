# Quinquis

Juego de cartas por turnos con baraja española (40 cartas), implementado en Python.

## Estado del proyecto

- Motor de juego desacoplado de la interfaz.
- Interfaz de consola totalmente funcional.
- Interfaz GUI básica con `tkinter`.
- Tests de reglas críticas con `pytest`.

## Estructura

- `quinquis/models.py`: modelos y constantes de cartas.
- `quinquis/engine.py`: reglas, estado y lógica del juego (sin `print/input`).
- `quinquis/console_ui.py`: capa de consola.
- `quinquis/gui.py`: capa GUI.
- `quinquis/ai_bridge.py` y `quinquis/mcp_server.py`: modo IA (una IA externa controla a la CPU por MCP).
- `main.py`: punto de entrada.
- `tests/test_engine.py`: tests del motor.

## Reglas del juego

1. Se usan 40 cartas: `Espadas`, `Bastos`, `Copas`, `Oros`.
2. Empiezan 4 cartas por jugador.
3. Objetivo: quedarse sin cartas antes que el rival.
4. Cada baza:
   - Sale quien tiene el turno.
   - El otro responde.
5. Al responder:
   - Si tienes el palo de salida, debes jugarlo.
   - Si no lo tienes, robas hasta encontrarlo.
   - Si el mazo termina sin ese palo, tomas la carta que salió.
6. Si ambos juegan el mismo palo, gana la carta más fuerte.
7. Si los palos son distintos, mantiene la salida quien abrió la baza.

### Orden de fuerza

- `Espadas/Bastos`: `As < 2 < 3 < 4 < 5 < 6 < 7 < Sota < Caballo < Rey`
- `Copas/Oros`: `Rey < Caballo < Sota < 7 < 6 < 5 < 4 < 3 < 2 < As`

### IA de la CPU al responder

- Si puede ganar, juega la carta más baja que todavía gana.
- Si no puede ganar, descarta la carta más baja de ese palo.
- En modo `abuelo`, además simula la baza actual y la siguiente para elegir una respuesta
  favorable al corto plazo y mantener ventaja de mano/turno.

## Ejecución

Requisitos: Python 3.10+.

### Consola

```bash
python main.py --ui console
```

### GUI

```bash
python main.py --ui gui --mode normal
```

### GUI con cartas dibujadas

```bash
python main.py --ui gui_cards --mode normal
```

`--mode` acepta: `facil`, `normal`, `agresivo`, `defensivo`, `abuelo`, `ia`.
`--ui` acepta: `ask`, `console`, `gui`, `gui_cards`.

Sin parámetros (`python main.py`), el programa pregunta al inicio qué interfaz usar.

## Modo IA: otra IA controla a la máquina (MCP)

En el modo `ia` la CPU no decide sola: el juego levanta un servidor
[MCP](https://modelcontextprotocol.io) local y es una IA externa (Claude Code,
Claude Desktop o cualquier cliente MCP) la que elige las cartas de la máquina.
La IA solo ve lo que vería una persona: su mano, la mesa, cuántas cartas tienen
el rival y el mazo, el marcador y el historial. Nunca la mano del jugador.

Dependencia extra (solo para este modo):

```bash
python -m pip install "mcp>=2"
```

Arranca el juego en modo IA (GUI con cartas o consola, opción 6 del menú):

```bash
python main.py --ui gui_cards --mode ia
```

```bash
python main.py --ui console
```

El servidor escucha en `http://127.0.0.1:8765/mcp` (cámbialo con `--mcp-port`).
El repositorio trae `.mcp.json`, así que Claude Code abierto en esta carpeta lo
ofrece directamente; en otro sitio se añade con:

```bash
claude mcp add --transport http quinquis http://127.0.0.1:8765/mcp
```

Después basta con pedirle a la IA algo como «juega al Quinquis como la máquina».

Herramientas que expone:

| Herramienta | Qué hace |
|---|---|
| `esperar_turno(timeout_segundos=60)` | Bloquea hasta que le toque a la máquina o acabe la partida y devuelve el estado. |
| `jugar_carta(carta)` | Juega una carta por índice (`"2"`) o nombre (`"Sota-Oros"`); valida que sea legal. |
| `estado()` | Estado actual sin esperar. |
| `reglas()` | Reglas y orden de fuerza. |

Mientras la IA piensa, el juego queda bloqueado esperando su jugada. Robar cuando
no se tiene el palo sigue siendo automático. Código: `quinquis/ai_bridge.py`
(puente seguro entre hilos) y `quinquis/mcp_server.py` (servidor).

## Cartas SVG de alta calidad

La interfaz `gui_cards` usa la baraja SVG ubicada en:

- `assets/spanish-playing-cards-svg`

Renderizado en runtime:

- `resvg_py` para convertir SVG a PNG
- `Pillow` para mostrar imágenes en Tkinter

Instalación recomendada:

```bash
python -m pip install --user resvg_py pillow
```

## Tests

```bash
pytest -q
```
