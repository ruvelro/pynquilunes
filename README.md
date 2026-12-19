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
- `--mode`: `defensivo`, `normal`, `agresivo`, `abuelo` (`facil` se acepta como alias de `defensivo`).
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

\* Medido en 3.000 partidas simuladas por caso contra un jugador que sigue siempre el botón
«Sugerencia». El valor bajo es cuando abre el jugador y el alto cuando abre la CPU; el resto
hasta 100 % son victorias del jugador y un 5–10 % de empates.

## Estructura

- `main.py`: punto de entrada; carga solo la interfaz que se pide.
- `quinquis/models.py`: cartas, palos, fuerza y lista de modos.
- `quinquis/engine.py`: reglas, estado e IA. No hace entrada/salida.
- `quinquis/console_ui.py`: interfaz de consola.
- `quinquis/gui_simple.py`: ventana sencilla con `tkinter` (`--ui gui`).
- `quinquis/gui.py`: ventana con la baraja SVG (`--ui gui_cards`).
- `tests/test_engine.py`: tests del motor.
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
