"""Genera las imágenes de la baraja para la app móvil (`app/assets/cards/`).

Rasteriza los SVG originales a WebP con las esquinas redondeadas. Los SVG (87 MB,
obra de Basquetteur, CC BY-SA 3.0) ya no están en el repositorio: siguen en el
historial de git (`assets/spanish-playing-cards-svg/`). Uso:

    python -m pip install pillow resvg_py
    python tools/render_app_cards.py RUTA_A_LOS_SVG

La versión de escritorio usa otros PNG, que salen de `tools/render_cards.py`.
"""

from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path

import resvg_py
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "app" / "assets" / "cards"

WIDTH = 360
HEIGHT = int(WIDTH * 1.54)
# El dibujo se hace al doble y se reduce para suavizar bordes.
SCALE = 2

SUITS = ("swords", "clubs", "cups", "coins")
RANKS = (1, 2, 3, 4, 5, 6, 7, 10, 11, 12)  # la baraja de 40 no usa ni 8 ni 9


def render(svg: Path) -> Image.Image:
    w, h = WIDTH * SCALE, HEIGHT * SCALE
    png = resvg_py.svg_to_bytes(svg_path=str(svg), width=w, height=h, background="white")
    image = Image.open(BytesIO(bytes(png))).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)

    radius = int(w * 0.075)
    ImageDraw.Draw(image).rounded_rectangle((1, 1, w - 2, h - 2), radius, outline="#cbd5e1", width=3 * SCALE)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
    image.putalpha(mask)
    return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1])
    TARGET.mkdir(parents=True, exist_ok=True)
    names = ["card_back"] + [f"card_{suit}_{rank:02d}" for suit in SUITS for rank in RANKS]
    total = 0
    for name in names:
        out = TARGET / f"{name}.webp"
        render(source / f"{name}.svg").save(out, "WEBP", quality=88, method=6)
        total += out.stat().st_size
    print(f"{len(names)} imágenes en {TARGET.relative_to(ROOT)} ({total / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
