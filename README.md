# Quinquis

Juego de cartas por turnos contra la CPU con baraja española (40 cartas), escrito en Python.

## Puesta en marcha

Requisitos: Python 3.10 o superior. Las interfaces gráficas necesitan además `tkinter`
(en macOS con Homebrew: `brew install python-tk`; en Debian/Ubuntu: `sudo apt install python3-tk`).

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Eso instala `pillow` y `resvg_py` (para dibujar la baraja) y `pytest`.

## Jugar

```bash
python main.py                              # pregunta qué interfaz usar
python main.py --ui console                 # consola (no necesita tkinter ni Pillow)
python main.py --ui gui --mode normal       # ventana sencilla, sin imágenes
python main.py --ui gui_cards --mode abuelo # ventana con la baraja dibujada
```

- `--ui`: `ask` (por defecto), `console`, `gui`, `gui_cards`.
- `--mode`: `defensivo`, `normal`, `agresivo`, `abuelo` o `ia` (`facil` se acepta como alias de `defensivo`).
  Solo fija el modo inicial de las GUI; en la consola se elige en el menú.

En la GUI con cartas se juega con un clic sobre la carta (las que no puedes jugar salen atenuadas)
y se roba con un clic en el mazo. El modo de la CPU se cambia en la barra superior. Atajos:
`1`–`9` jugar la carta en esa posición, `D` robar, `S` sugerencia, `Enter` jugar la carta sugerida
o tomar la carta de salida, `N` nueva partida.

## Reglas

1. Se reparten 4 cartas a cada uno; el resto forma el mazo.
2. Gana quien se queda antes sin cartas. Si los dos se quedan sin cartas en la misma baza, empate.
3. En cada baza sale quien tiene el turno y el otro responde:
   - Si tiene el palo de salida, está obligado a jugarlo.
   - Si no lo tiene, roba del mazo hasta que le salga y lo juega (se queda con el resto de lo robado).
   - Si el mazo se acaba sin ese palo, se lleva a la mano la carta de salida.
4. Gana la baza la carta más fuerte, y su dueño sale en la siguiente. Si el rival no pudo
   responder, conserva la salida quien abrió.
5. Las cartas jugadas van al descarte y no vuelven al juego.
6. La primera partida la abre el jugador; después abre quien ganó la anterior.

### Orden de fuerza

- Espadas y Bastos: `As < 2 < 3 < 4 < 5 < 6 < 7 < Sota < Caballo < Rey`
- Copas y Oros: `Rey < Caballo < Sota < 7 < 6 < 5 < 4 < 3 < 2 < As`

## Modos de la CPU

| Modo | Cómo juega | Victorias de la CPU* |
| --- | --- | --- |
| `defensivo` | Sale con su carta más floja; responde ganando con lo justo. | 40–48 % |
| `normal` | Sale con su carta más fuerte; responde ganando con lo justo. | 44–49 % |
| `agresivo` | Sale con la carta más alta de su palo más largo; responde con la más alta que gane. | 49–53 % |
| `abuelo` | Hace trampa: ve tu mano y cuenta qué cartas quedan en el mazo. Sale por palos que no tienes para hacerte robar y, con el mazo agotado, calcula la partida con una búsqueda minimax. | 68–80 % |

Además está el modo `ia`, en el que juega otra IA conectada por MCP (ver «Modo IA»).

\* Medido en 3.000 partidas simuladas por caso contra un jugador que sigue siempre el botón
«Sugerencia». El valor bajo es cuando abre el jugador y el alto cuando abre la CPU; el resto
hasta 100 % son victorias del jugador y un 5–10 % de empates.

## Modo IA: otra IA controla a la máquina (MCP)

En el modo `ia` la CPU no decide sola: el juego levanta un servidor
[MCP](https://modelcontextprotocol.io) local y es una IA externa (Claude Code,
Claude Desktop o cualquier cliente MCP) la que elige las cartas de la máquina.
La IA solo ve lo que vería una persona: su mano, la mesa, cuántas cartas tienen
el rival y el mazo, el marcador y el historial. Nunca la mano del jugador.

Dependencia extra (solo para este modo):

```bash
python -m pip install -e ".[ia]"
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

## App móvil (Android e iOS)

En `app/` hay una versión del juego para móvil hecha con [Flutter](https://flutter.dev): el mismo
motor, reescrito en Dart, y una mesa pensada para tocar. Se juega en vertical, la mano se ordena
por palos y se desliza cuando hay muchas cartas, y el marcador y el modo se guardan entre
sesiones. Tiene los modos `defensivo`, `normal`, `agresivo` y `abuelo`; el modo `ia` no existe en
móvil porque necesita el servidor MCP local.

<img src="docs/app-android.png" alt="Quinquis en Android" width="300">

Requisitos: Flutter 3.44 o superior, Android Studio (SDK de Android) y, para iOS, un Mac con Xcode.

```bash
cd app
flutter pub get
flutter test            # motor y partidas completas a través de la interfaz
flutter run             # en el emulador o dispositivo conectado
flutter build apk       # Android: build/app/outputs/flutter-apk/app-release.apk
flutter build ipa       # iOS: necesita una cuenta de desarrollador de Apple para firmar
```

- `app/lib/engine/`: port a Dart de `quinquis/models.py` y `quinquis/engine.py`. Si cambian las
  reglas o la CPU en Python, hay que llevar el cambio aquí (y a `app/test/engine_test.dart`, que
  replica `tests/test_engine.py`).
- `app/lib/game_controller.dart`: flujo de la partida (turnos, pausas, mensajes, marcador).
- `app/lib/ui/`: la mesa, las cartas y los paneles de modo, historial y reglas.
- `app/assets/cards/`: la baraja en WebP. Los SVG originales pesan 87 MB, así que se rasterizan
  con `python tools/render_cards.py` (usa `pillow` y `resvg_py`). El icono sale de
  `python tools/make_icon.py` seguido de `dart run flutter_launcher_icons` dentro de `app/`.

El identificador de la app es `net.ruvelro.quinquis`. Antes de publicar en Google Play hay que
configurar una clave de firma propia: ahora mismo la versión `release` de Android se firma con la
clave de depuración que trae la plantilla de Flutter.

## Estructura

- `main.py`: punto de entrada; carga solo la interfaz que se pide.
- `quinquis/models.py`: cartas, palos, fuerza y lista de modos.
- `quinquis/engine.py`: reglas, estado e IA. No hace entrada/salida.
- `quinquis/console_ui.py`: interfaz de consola.
- `quinquis/gui_simple.py`: ventana sencilla con `tkinter` (`--ui gui`).
- `quinquis/gui.py`: ventana con la baraja SVG (`--ui gui_cards`).
- `quinquis/ai_bridge.py` y `quinquis/mcp_server.py`: modo `ia` (otra IA controla a la CPU por MCP).
- `tests/test_engine.py`: tests del motor. `tests/test_ai_control.py`: modo `ia` y servidor MCP.
- `assets/spanish-playing-cards-svg/`: baraja SVG (obra de Basquetteur, licencia CC BY-SA 3.0;
  ver el README de esa carpeta).

### Cómo usan el motor las interfaces

Cada baza sigue el mismo ciclo sobre `GameEngine`:

1. Salida: `lead_by_player(i)` o `lead_by_cpu()`.
2. Respuesta: `respond_by_cpu()`, o el jugador con `respond_by_player(i)`. Si no tiene el palo,
   `draw_one_for_player_response()` mientras `player_can_draw_for_response()`, y
   `player_cannot_respond_take_lead()` cuando `player_must_take_lead()`.
3. Cierre: `resolve_trick()`, `clear_table()` y `check_match_end()`.

`suggest_player_move()` devuelve la carta recomendada sin mirar la mano de la CPU.

## Tests

```bash
python -m pytest -q
```

Cubren reparto, fuerza de las cartas, las decisiones de cada modo, el robo carta a carta, tomar
la carta de salida, la validación de turnos, el final de partida y partidas completas simuladas
en todos los modos (sin cartas perdidas ni duplicadas).
