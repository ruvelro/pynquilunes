# Quinquis

Juego de cartas por turnos contra la CPU con baraja española (40 cartas), escrito en Python.

## Puesta en marcha

Requisitos: Python 3.10 o superior. Las interfaces gráficas necesitan además `tkinter`
(en macOS con Homebrew: `brew install python-tk`; en Debian/Ubuntu: `sudo apt install python3-tk`).

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[gui,dev]"
```

El extra `gui` instala `pillow`, que solo hace falta para la ventana con la baraja dibujada (la consola
y la ventana sencilla funcionan sin nada más); `dev` trae las herramientas de desarrollo (`pytest`,
`ruff`, `mypy`) y `ia` el servidor MCP del modo IA.
Una vez instalado también se puede lanzar con `quinquis` o `python -m quinquis` en lugar de `python main.py`.

## Jugar

```bash
python main.py                              # pregunta qué interfaz usar
python main.py --ui console                 # consola (no necesita tkinter ni Pillow)
python main.py --ui gui --mode normal       # ventana sencilla, sin imágenes
python main.py --ui gui_cards --mode abuelo # ventana con la baraja dibujada
```

- `--ui`: `ask` (por defecto), `console`, `gui`, `gui_cards`.
- `--mode`: `defensivo`, `normal`, `agresivo`, `abuelo` o `ia` (`facil` se acepta como alias de `defensivo`).
  Es el modo con el que se empieza: en las ventanas, `normal` si no se indica; en la consola, sin él
  se abre el menú y con él se entra directamente a jugar.

En la GUI con cartas se juega con un clic sobre la carta (las que no puedes jugar salen atenuadas)
y se roba con un clic en el mazo. El modo de la CPU se cambia en la barra superior. Atajos:
`1`–`9` y `0` jugar la carta en esa posición (el `0` es la décima), `←` `→` marcar una carta jugable
(sirve con manos de cualquier tamaño), `D` robar, `S` sugerencia, `Enter` jugar la carta marcada o
sugerida, o tomar la carta de salida, y `N` nueva partida.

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
| `defensivo` | Sale con su carta más floja; responde ganando con lo justo. No cuenta cartas. | 23–32 % |
| `normal` | Sale con su carta más fuerte; responde ganando con lo justo. Con el mazo agotado deduce tu mano por las cartas que han salido y calcula el final con una búsqueda minimax. | 31–37 % |
| `agresivo` | Cuenta las cartas que han salido desde el principio: sale por donde es más probable que no puedas seguir o ganar, y responde con la más alta que gane. También calcula el final. | 36–42 % |
| `abuelo` | Hace trampa: ve tu mano y cuenta qué cartas quedan en el mazo. Sale por palos que no tienes para hacerte robar y calcula el final. | 42–54 % |

Además está el modo `ia`, en el que juega otra IA conectada por MCP (ver «Modo IA»).

\* Medido en 3.000 partidas simuladas por caso contra un jugador que sigue siempre el botón
«Sugerencia», que juega bien: cuenta las cartas que han salido (nunca mira la mano de la CPU) y
calcula el final cuando se acaba el mazo. El valor bajo es cuando abre el jugador y el alto cuando
abre la CPU; el resto hasta 100 % son victorias del jugador y empates (un 7 % en `defensivo`, un
13 % en `normal` y un 21–25 % en los dos modos difíciles). Contra un jugador que echa cartas al
azar, la CPU gana un 45 %, 59 %, 67 % y 77 % respectivamente.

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

Arranca el juego en modo IA (vale cualquiera de las tres interfaces):

```bash
python main.py --ui gui_cards --mode ia
```

```bash
python main.py --ui console --mode ia
```

El servidor escucha en `http://127.0.0.1:8765/mcp` (cámbialo con `--mcp-port`).
Para que Claude Code abierto en esta carpeta lo ofrezca directamente, copia el ejemplo
(la copia no se sube al repositorio):

```bash
cp .mcp.example.json .mcp.json
```

En otro sitio se añade con:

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

Mientras la IA piensa, el juego espera su jugada. Si no hay ninguna IA conectada, a los
60 segundos la CPU juega esa carta sola (como en modo Normal); si la hay pero no contesta,
a los 180. Robar cuando no se tiene el palo sigue siendo automático. Código: `quinquis/ai_bridge.py`
(puente seguro entre hilos) y `quinquis/mcp_server.py` (servidor).

## App móvil (Android e iOS)

En `app/` hay una versión del juego para móvil hecha con [Flutter](https://flutter.dev): el mismo
motor, reescrito en Dart, y una mesa pensada para tocar. Se juega en vertical, la mano se ordena
por palos y se desliza cuando hay muchas cartas, y el marcador, el modo y la partida a medias
se guardan: al volver a abrir la app se sigue donde se dejó. Tiene los modos `defensivo`, `normal`, `agresivo` y `abuelo`; el modo `ia` no existe en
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
- `app/assets/cards/`: la baraja en WebP, generada con
  `python tools/render_app_cards.py RUTA_A_LOS_SVG` (usa `pillow` y `resvg_py`; los SVG
  originales están en el historial de git). El icono sale de `python tools/make_icon.py`
  seguido de `dart run flutter_launcher_icons` dentro de `app/`.

### Instalarla en un móvil

- **Android**: `flutter build apk --release --split-per-abi` deja en
  `build/app/outputs/flutter-apk/` un APK por arquitectura; el de casi cualquier móvil actual es
  `app-arm64-v8a-release.apk`. Se copia al teléfono y se abre (hay que permitir instalar apps de
  origen desconocido). Con el móvil conectado por USB y la depuración activada también vale
  `flutter install`.
- **iPhone**: con el móvil conectado al Mac y tu cuenta de Apple añadida en Xcode,
  `flutter run --release`. Con una cuenta gratuita la app caduca a los 7 días y hay que
  reinstalarla; con una de pago dura un año.

El identificador de la app es `net.ruvelro.quinquis`. Antes de publicar en Google Play hay que
configurar una clave de firma propia: ahora mismo la versión `release` de Android se firma con la
clave de depuración que trae la plantilla de Flutter (sirve para instalarla a mano, no para la
tienda).

## Estructura

- `quinquis/cli.py`: punto de entrada; carga solo la interfaz que se pide. `main.py` es un atajo para
  lanzarlo sin instalar.
- `quinquis/models.py`: cartas, palos, fuerza y lista de modos.
- `quinquis/engine.py`: reglas, estado e IA. No hace entrada/salida.
- `quinquis/console_ui.py`: interfaz de consola.
- `quinquis/gui_simple.py`: ventana sencilla con `tkinter` (`--ui gui`).
- `quinquis/gui.py`: ventana con la baraja dibujada (`--ui gui_cards`).
- `quinquis/ai_bridge.py` y `quinquis/mcp_server.py`: modo `ia` (otra IA controla a la CPU por MCP).
- `tests/`: `test_engine.py` (motor), `test_ai_control.py` (modo `ia` y servidor MCP), `test_console.py`,
  `test_cli.py` y `test_gui.py` (interfaces; los de las ventanas se saltan si no hay pantalla o `tkinter`).
- `quinquis/assets/cards/`: baraja en PNG (obra de Basquetteur, licencia CC BY-SA 3.0; ver el
  README de esa carpeta). Se generó con `tools/render_cards.py` a partir de los SVG originales,
  que siguen en el historial de git.

### Cómo usan el motor las interfaces

Cada baza sigue el mismo ciclo sobre `GameEngine`:

1. Salida: `lead_by_player(i)` o `lead_by_cpu()`.
2. Respuesta: `respond_by_cpu()`, o el jugador con `respond_by_player(i)`. Si no tiene el palo,
   `draw_one_for_player_response()` mientras `player_can_draw_for_response()`, y
   `player_cannot_respond_take_lead()` cuando `player_must_take_lead()`.
3. Cierre: `resolve_trick()`, `clear_table()` y `check_match_end()`.

`suggest_player_move()` devuelve la carta recomendada sin mirar la mano de la CPU: cuenta las
cartas que ya han salido. Cuando alguien se lleva la carta de salida, pasa a su mano en ese momento
y la mesa queda vacía (`state.taken_card` la recuerda hasta `clear_table()`).

## Tests

```bash
python -m pytest -q
ruff check .
mypy
```

Las tres comprobaciones se ejecutan también en GitHub Actions (`.github/workflows/ci.yml`).

Cubren reparto, fuerza de las cartas, las decisiones de cada modo, el robo carta a carta, tomar
la carta de salida, la validación de turnos, el final de partida y partidas completas simuladas
en todos los modos (sin cartas perdidas ni duplicadas), además del flujo de la consola, los argumentos de
`main.py` y una partida completa en cada ventana.

## Licencia

El código se distribuye bajo licencia [MIT](LICENSE). Las imágenes de la baraja
(`quinquis/assets/cards/`) son obra de Basquetteur y mantienen su licencia CC BY-SA 3.0.
