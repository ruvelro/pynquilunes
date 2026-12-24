"""Genera los PNG de la baraja (`quinquis/assets/cards/`) a partir de los SVG originales.

Los SVG (87 MB, obra de Basquetteur, CC BY-SA 3.0) ya no están en el repositorio:
siguen en el historial de git (`assets/spanish-playing-cards-svg/`). Uso:

    python -m pip install pillow resvg_py
    python tools/render_cards.py RUTA_A_LOS_SVG
"""

from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path

import resvg_py
from PIL import Image

WIDTH, HEIGHT = 320, 492
# El juego usa 40 cartas: sin ochos ni nueves.
RANKS = (1, 2, 3, 4, 5, 6, 7, 10, 11, 12)
SUITS = ("swords", "clubs", "cups", "coins")
OUT = Path(__file__).resolve().parent.parent / "quinquis" / "assets" / "cards"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1])
    names = ["card_back"] + [f"card_{suit}_{rank:02d}" for suit in SUITS for rank in RANKS]
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        png = resvg_py.svg_to_bytes(
            svg_path=str(source / f"{name}.svg"), width=WIDTH, height=HEIGHT, background="white"
        )
        image = Image.open(BytesIO(bytes(png))).convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
        image.save(OUT / f"{name}.png", optimize=True)
    print(f"{len(names)} cartas en {OUT}")


if __name__ == "__main__":
    main()
