"""Genera el icono de la app móvil a partir de dos cartas de la baraja.

Deja en `app/assets/icon` el icono completo (iOS y Android antiguos) y el primer
plano del icono adaptativo de Android. Después hay que aplicar los cambios con:

    cd app && dart run flutter_launcher_icons

Requiere haber generado antes las cartas con `tools/render_app_cards.py`.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
CARDS = ROOT / "app" / "assets" / "cards"
TARGET = ROOT / "app" / "assets" / "icon"

SIZE = 1024
FELT = (27, 94, 58)
FELT_LIGHT = (40, 128, 84)


def felt() -> Image.Image:
    """Tapete con un foco de luz en el centro."""
    glow = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(glow).ellipse((SIZE * 0.08, SIZE * 0.08, SIZE * 0.92, SIZE * 0.92), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(SIZE * 0.16))
    return Image.composite(Image.new("RGB", (SIZE, SIZE), FELT_LIGHT), Image.new("RGB", (SIZE, SIZE), FELT), glow)


def cards(scale: float) -> Image.Image:
    """El As de Oros sobre el Rey de Espadas, en abanico, con sombra."""
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    width = int(SIZE * 0.4 * scale)
    for name, angle, dx in (("card_swords_12", 13, -0.105), ("card_coins_01", -9, 0.095)):
        card = Image.open(CARDS / f"{name}.webp").convert("RGBA")
        card = card.resize((width, int(width * card.height / card.width)), Image.Resampling.LANCZOS)
        card = card.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        x = int(SIZE / 2 + dx * SIZE * scale - card.width / 2)
        y = int(SIZE / 2 - card.height / 2)
        shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        shadow.paste((0, 0, 0, 130), (x + 6, y + 16), card.getchannel("A"))
        layer = Image.alpha_composite(layer, shadow.filter(ImageFilter.GaussianBlur(14)))
        layer.alpha_composite(card, (x, y))
    return layer


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    icon = felt().convert("RGBA")
    icon.alpha_composite(cards(1.0))
    icon.convert("RGB").save(TARGET / "icon.png")  # iOS no admite transparencia
    felt().save(TARGET / "background.png")
    # Android recorta el icono adaptativo: el dibujo va en el 66 % central.
    cards(0.74).save(TARGET / "foreground.png")
    print(f"Icono en {TARGET.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
