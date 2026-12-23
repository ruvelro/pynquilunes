from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox
from typing import TYPE_CHECKING, Callable, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageTk

from .ai_bridge import CpuBridge, RequestKind, cpu_view
from .engine import GameEngine
from .models import AI_MODE, CPU_MODES, Card, CpuMode, normalize_mode

if TYPE_CHECKING:
    from .mcp_server import McpServerThread

# Baraja en PNG, dentro del paquete para que también esté al instalarlo.
CARDS_DIR = Path(__file__).resolve().parent / "assets" / "cards"

# Proporción alto/ancho de la baraja.
RATIO = 1.54

# Paleta.
FELT = "#1b5e3a"
FELT_LIGHT = "#22704a"
FELT_LINE = "#4a9a72"
PANEL = "#0f241b"
PANEL_SOFT = "#183a2b"
TEXT = "#ecfdf5"
MUTED = "#a7c4b5"
GOLD = "#fbbf24"
GOLD_DARK = "#d97706"
INK = "#1c1917"

# Fuente de la interfaz: la primera de estas que tenga el sistema (ver `pick_font`).
FONT_CANDIDATES = ("Helvetica Neue", "Segoe UI", "Noto Sans", "DejaVu Sans", "Helvetica", "Arial")
FONT = FONT_CANDIDATES[0]


def pick_font(root: tk.Misc) -> str:
    available = set(tkfont.families(root))
    return next((name for name in FONT_CANDIDATES if name in available), "TkDefaultFont")

RULES_TEXT = (
    "Objetivo\n"
    "Quedarte sin cartas antes que la CPU.\n\n"
    "Cada baza\n"
    "• Quien tiene la salida juega una carta.\n"
    "• El otro debe responder con el mismo palo.\n"
    "• Si no lo tienes, robas del mazo hasta que salga.\n"
    "• Si el mazo se acaba, te llevas la carta de salida.\n"
    "• Gana la carta más fuerte y su dueño sale después.\n"
    "• Abre cada partida quien ganó la anterior.\n\n"
    "Fuerza de las cartas\n"
    "• Espadas y Bastos: As < 2 … 7 < Sota < Caballo < Rey\n"
    "• Copas y Oros: Rey < Caballo < Sota < 7 … 2 < As\n\n"
    "Controles\n"
    "• Clic en una carta: jugarla\n"
    "• 1–9 y 0: jugar la carta en esa posición\n"
    "• Flechas ← →: elegir carta; Enter la juega\n"
    "• D o clic en el mazo: robar\n"
    "• S: sugerencia\n"
    "• Enter: jugar la marcada o tomar la carta\n"
    "• N: nueva partida"
)
RULES_TITLES = ("Objetivo", "Cada baza", "Fuerza de las cartas", "Controles")


class CardImages:
    """Carga la baraja PNG una vez y la sirve reescalada, con esquinas redondeadas."""

    BASE_W = 320
    SUITS = {"Espadas": "swords", "Bastos": "clubs", "Copas": "cups", "Oros": "coins"}
    RANKS = {"As": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "Sota": 10, "Caballo": 11, "Rey": 12}

    def __init__(self, assets_root: Path) -> None:
        self.assets_root = assets_root
        self._base: dict[str, Image.Image] = {}
        self._tk: dict[tuple[str, int, bool], ImageTk.PhotoImage] = {}
        self._shadows: dict[int, ImageTk.PhotoImage] = {}
        self._sizes: frozenset[int] = frozenset()

    def use_sizes(self, *widths: int) -> None:
        """Anchos que usa la mesa ahora. Al cambiar (ventana redimensionada) se sueltan las
        imágenes de los anchos viejos, que si no se acumularían sin límite."""
        sizes = frozenset(widths)
        if sizes != self._sizes:
            self._sizes = sizes
            self._tk = {key: image for key, image in self._tk.items() if key[1] in sizes}
            self._shadows = {width: image for width, image in self._shadows.items() if width in sizes}

    def _image_path(self, card: Optional[Card]) -> Path:
        if card is None:
            return self.assets_root / "card_back.png"
        return self.assets_root / f"card_{self.SUITS[card.palo]}_{self.RANKS[card.valor]:02d}.png"

    def _placeholder(self, card: Optional[Card], w: int, h: int) -> Image.Image:
        if card is None:
            image = Image.new("RGBA", (w, h), "#1e3a8a")
            draw = ImageDraw.Draw(image)
            for offset in range(-h, w, 28):
                draw.line((offset, 0, offset + h, h), fill="#3b5fc4", width=6)
            return image
        image = Image.new("RGBA", (w, h), "white")
        draw = ImageDraw.Draw(image)
        color = {"Espadas": "#1d4ed8", "Bastos": "#15803d", "Copas": "#b91c1c", "Oros": "#b45309"}[card.palo]
        try:
            big, small = ImageFont.load_default(size=72), ImageFont.load_default(size=40)
        except TypeError:  # Pillow antiguo sin tamaño
            big = small = ImageFont.load_default()
        draw.text((w // 2, h // 2 - 40), card.valor, fill=color, font=big, anchor="mm")
        draw.text((w // 2, h // 2 + 50), card.palo, fill=color, font=small, anchor="mm")
        return image

    def _base_image(self, card: Optional[Card]) -> Image.Image:
        key = "back" if card is None else str(card)
        cached = self._base.get(key)
        if cached is not None:
            return cached

        w, h = self.BASE_W, int(self.BASE_W * RATIO)
        image: Optional[Image.Image] = None
        try:
            with Image.open(self._image_path(card)) as source:
                image = source.convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
        except OSError:  # falta el fichero o está dañado: se dibuja una carta sencilla
            image = None
        if image is None:
            image = self._placeholder(card, w, h)

        radius = int(w * 0.075)
        ImageDraw.Draw(image).rounded_rectangle((1, 1, w - 2, h - 2), radius, outline="#cbd5e1", width=3)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
        image.putalpha(mask)
        self._base[key] = image
        return image

    def get(self, card: Optional[Card], width: int, *, dim: bool = False) -> ImageTk.PhotoImage:
        """Imagen de la carta (o del reverso si `card` es None) con el ancho pedido."""
        key = ("back" if card is None else str(card), width, dim)
        cached = self._tk.get(key)
        if cached is not None:
            return cached
        image = self._base_image(card).resize((width, int(width * RATIO)), Image.Resampling.LANCZOS)
        if dim:
            alpha = image.getchannel("A")
            image = ImageEnhance.Brightness(image.convert("RGB")).enhance(0.55).convert("RGBA")
            image.putalpha(alpha)
        photo = ImageTk.PhotoImage(image)
        self._tk[key] = photo
        return photo

    def shadow(self, width: int) -> ImageTk.PhotoImage:
        cached = self._shadows.get(width)
        if cached is not None:
            return cached
        pad = 10
        w, h = width + 2 * pad, int(width * RATIO) + 2 * pad
        image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(image).rounded_rectangle(
            (pad, pad, w - pad, h - pad), int(width * 0.075), fill=(0, 0, 0, 120)
        )
        photo = ImageTk.PhotoImage(image.filter(ImageFilter.GaussianBlur(5)))
        self._shadows[width] = photo
        return photo


def round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> int:
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]  # fmt: skip
    return canvas.create_polygon(points, smooth=True, **kw)


class Pill(tk.Label):
    """Botón plano con colores propios (los botones nativos de macOS ignoran el color de fondo)."""

    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None], *, accent: bool = False) -> None:
        super().__init__(parent, text=text, font=(FONT, 12, "bold"), padx=14, pady=6, cursor="hand2")
        self.command = command
        self.accent = accent
        self.selected = False
        self._hover = False
        self.bind("<Button-1>", lambda _e: self.command())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._paint()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._paint()

    def set_selected(self, selected: bool) -> None:
        if selected != self.selected:
            self.selected = selected
            self._paint()

    def _paint(self) -> None:
        if self.accent or self.selected:
            self.configure(bg=GOLD_DARK if self._hover and self.accent else GOLD, fg=INK)
        else:
            self.configure(bg=FELT_LIGHT if self._hover else PANEL_SOFT, fg=TEXT)


class QuinquisGUI:
    RESULT_TEXT = {
        "Jugador": ("¡Has ganado!", "Te quedaste sin cartas antes que la CPU."),
        "CPU": ("Gana la CPU", "Se quedó sin cartas antes que tú."),
        "Empate": ("Empate", "Os quedasteis sin cartas a la vez."),
    }

    def __init__(self, mode: CpuMode = "normal", mcp_port: Optional[int] = None) -> None:
        self.engine = GameEngine()
        self.mode: CpuMode = normalize_mode(mode)
        self.mcp_port = mcp_port
        self.bridge: Optional[CpuBridge] = None
        self.mcp_server: Optional[McpServerThread] = None
        self.engine.new_match(mode=self.mode)

        self.root = tk.Tk()
        global FONT
        FONT = pick_font(self.root)
        self.root.title("Quinquis")
        self.root.geometry("1180x760")
        self.root.minsize(1000, 680)
        self.root.configure(bg=PANEL)

        self.images = CardImages(CARDS_DIR)

        self.busy = False
        self.message = ""
        self.hint_index: Optional[int] = None
        self.hover_index: Optional[int] = None
        self.winner_slot: Optional[str] = None
        self.show_result = False
        self.hidden_slots: set[str] = set()
        self.sidebar_tab = "historial"
        self._jobs: list[str] = []
        self._resize_job: Optional[str] = None
        self._hand_boxes: list[tuple[int, int]] = []
        self._layout: dict[str, int] = {}
        self._history_shown = -1
        self._overlay_image: Optional[ImageTk.PhotoImage] = None

        self._build_topbar()
        self._build_body()

        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda _e: self._set_hover(None))
        self.canvas.bind("<Button-1>", self._on_click)
        for key in ("n", "N"):
            self.root.bind(f"<{key}>", lambda _e: self.request_new_match())
        for key in ("d", "D"):
            self.root.bind(f"<{key}>", lambda _e: self.draw_card())
        for key in ("s", "S"):
            self.root.bind(f"<{key}>", lambda _e: self.suggest())
        self.root.bind("<Return>", lambda _e: self.confirm())
        for digit in range(1, 10):
            self.root.bind(str(digit), lambda _e, i=digit - 1: self.play_card(i))  # type: ignore[misc]
        self.root.bind("0", lambda _e: self.play_card(9))
        self.root.bind("<Left>", lambda _e: self.move_selection(-1))
        self.root.bind("<Right>", lambda _e: self.move_selection(1))

        self.root.update_idletasks()
        if self.mode == AI_MODE and not self._ensure_ai_server():
            self.mode = "normal"
            self.engine.new_match(mode=self.mode)
        self._begin_trick()

    # ------------------------------------------------------------ construcción

    def _build_topbar(self) -> None:
        bar = tk.Frame(self.root, bg=PANEL)
        bar.pack(fill="x", padx=16, pady=(12, 10))

        tk.Label(bar, text="Quinquis", bg=PANEL, fg=TEXT, font=(FONT, 20, "bold")).pack(side="left")
        tk.Label(bar, text="CPU", bg=PANEL, fg=MUTED, font=(FONT, 12)).pack(side="left", padx=(28, 8))

        self.mode_pills: dict[str, Pill] = {}
        for name in CPU_MODES:
            label = "IA" if name == AI_MODE else name.capitalize()
            pill = Pill(bar, label, lambda m=name: self.request_new_match(m))  # type: ignore[misc]
            pill.pack(side="left", padx=2)
            self.mode_pills[name] = pill

        Pill(bar, "Nueva partida", self.request_new_match, accent=True).pack(side="right")
        self.score_label = tk.Label(bar, bg=PANEL, fg=TEXT, font=(FONT, 13))
        self.score_label.pack(side="right", padx=20)

    def _build_body(self) -> None:
        body = tk.Frame(self.root, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        side = tk.Frame(body, bg=PANEL, width=290)
        side.pack(side="right", fill="y", padx=(14, 0))
        side.pack_propagate(False)

        self.mode_title = tk.Label(side, bg=PANEL, fg=GOLD, font=(FONT, 15, "bold"), anchor="w")
        self.mode_title.pack(fill="x")
        self.mode_text = tk.Label(
            side, bg=PANEL, fg=MUTED, font=(FONT, 12), anchor="w", justify="left", wraplength=280
        )
        self.mode_text.pack(fill="x", pady=(2, 14))

        tabs = tk.Frame(side, bg=PANEL)
        tabs.pack(fill="x", pady=(0, 8))
        self.tab_pills = {
            "historial": Pill(tabs, "Historial", lambda: self._show_tab("historial")),
            "reglas": Pill(tabs, "Reglas", lambda: self._show_tab("reglas")),
        }
        for pill in self.tab_pills.values():
            pill.pack(side="left", padx=(0, 4))

        self.side_text = tk.Text(
            side,
            wrap="word",
            bg=PANEL_SOFT,
            fg=TEXT,
            font=(FONT, 12),
            relief="flat",
            highlightthickness=0,
            padx=12,
            pady=10,
            spacing3=3,
            cursor="arrow",
            state="disabled",
        )
        self.side_text.pack(fill="both", expand=True)
        self.side_text.tag_configure("muted", foreground=MUTED)
        self.side_text.tag_configure("result", foreground=GOLD, spacing3=12)
        self.side_text.tag_configure("title", font=(FONT, 12, "bold"), foreground=GOLD)

        self.canvas = tk.Canvas(body, bg=FELT, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)

    # ------------------------------------------------------------------ tareas

    def _queue(self, delay_ms: int, callback: Callable[[], None]) -> None:
        job = ""

        def run() -> None:
            if job in self._jobs:
                self._jobs.remove(job)
            callback()

        job = self.root.after(delay_ms, run)
        self._jobs.append(job)

    def _cancel_jobs(self) -> None:
        for job in self._jobs:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        self._jobs.clear()

    # ------------------------------------------------------------------ estado

    def _waiting_for_card(self) -> bool:
        """El jugador puede jugar una carta ahora mismo."""
        engine = self.engine
        st = engine.state
        if self.busy or st.match_result is not None:
            return False
        if engine.player_response_pending():
            return not engine.player_must_draw_for_response()
        return not engine.trick_in_progress() and st.turn_player

    def _playable_indexes(self) -> set[int]:
        if not self._waiting_for_card():
            return set()
        st = self.engine.state
        if st.table_cpu is not None:
            return {i for i, c in enumerate(st.player_hand) if c.palo == st.table_cpu.palo}
        return set(range(len(st.player_hand)))

    def _in_progress(self) -> bool:
        st = self.engine.state
        return len(st.history) > 1 and st.match_result is None

    # ----------------------------------------------------------------- dibujo

    def _compute_layout(self) -> None:
        w = max(self.canvas.winfo_width(), 640)
        h = max(self.canvas.winfo_height(), 480)
        card_h = (h - 236) / 2.55
        card_w = int(max(64, min(170, card_h / RATIO, w / 7.5)))
        card_h = int(card_w * RATIO)
        small_w = int(card_w * 0.55)
        gap = int(card_w * 0.2)
        cx = w // 2
        mid_y = 40 + int(small_w * RATIO) + 36
        self._layout = {
            "w": w,
            "h": h,
            "cx": cx,
            "cw": card_w,
            "ch": card_h,
            "sw": small_w,
            "cpu_y": 40,
            "mid_y": mid_y,
            "hand_y": h - card_h - 28,
            "cpu_slot_x": cx - card_w - gap // 2,
            "player_slot_x": cx + gap // 2,
            "deck_x": max(24, cx - card_w - gap // 2 - int(card_w * 1.9)),
            "discard_x": min(w - card_w - 24, cx + gap // 2 + card_w + int(card_w * 0.9)),
            "banner_y": mid_y + card_h + 74,
        }

    def _card(self, x: float, y: float, card: Optional[Card], width: int, tags, *, dim: bool = False) -> None:
        self.canvas.create_image(x - 10, y - 6, image=self.images.shadow(width), anchor="nw", tags=tags)
        self.canvas.create_image(x, y, image=self.images.get(card, width, dim=dim), anchor="nw", tags=tags)

    def _empty_slot(self, x: int, y: int) -> None:
        L = self._layout
        round_rect(
            self.canvas, x, y, x + L["cw"], y + L["ch"], 14, fill="", outline=FELT_LINE, width=2, dash=(6, 5),
            tags="table",
        )

    def _label(self, x: float, y: float, text: str, *, size: int = 12, color: str = MUTED, bold: bool = False,
               anchor: str = "center", tags: str = "table") -> None:
        font = (FONT, size, "bold") if bold else (FONT, size)
        self.canvas.create_text(
            x, y, text=text, fill=color, font=font, anchor=anchor, tags=tags  # type: ignore[call-overload]
        )

    def _button(self, cx: float, y: float, text: str, tag: str, command: Callable[[], None], *, primary: bool) -> None:
        c = self.canvas
        width = 30 + 8.5 * len(text)
        fill, fg = (GOLD, INK) if primary else (PANEL_SOFT, TEXT)
        round_rect(c, cx - width / 2, y, cx + width / 2, y + 34, 16, fill=fill, outline="", tags=(tag, "table"))
        c.create_text(cx, y + 17, text=text, fill=fg, font=(FONT, 13, "bold"), tags=(tag, "table"))
        c.tag_bind(tag, "<Button-1>", lambda _e: command())
        c.tag_bind(tag, "<Enter>", lambda _e: c.configure(cursor="hand2"))
        c.tag_bind(tag, "<Leave>", lambda _e: c.configure(cursor=""))

    def refresh(self) -> None:
        """Redibuja toda la ventana a partir del estado del motor."""
        st = self.engine.state
        if self.bridge is not None:
            self.bridge.publish(cpu_view(self.engine))
        self._compute_layout()
        L = self._layout
        c = self.canvas
        c.delete("all")
        self.images.use_sizes(L["cw"], L["sw"])
        cw, ch, cx = L["cw"], L["ch"], L["cx"]

        # Tapete.
        c.create_oval(-L["w"] * 0.15, -L["h"] * 0.25, L["w"] * 1.15, L["h"] * 1.25, fill=FELT_LIGHT, outline="")

        # Mano de la CPU, boca abajo.
        n = len(st.cpu_hand)
        self._label(cx, 20, f"CPU · {n} carta{'s' if n != 1 else ''}", size=13, color=TEXT, bold=True)
        if n:
            step = min(L["sw"] * 0.62, (L["w"] * 0.56 - L["sw"]) / max(1, n - 1))
            x0 = cx - (step * (n - 1) + L["sw"]) / 2
            for i in range(n):
                self._card(x0 + step * i, L["cpu_y"], None, L["sw"], "table")

        # Mazo.
        deck_x, mid_y = L["deck_x"], L["mid_y"]
        can_draw = not self.busy and self.engine.player_can_draw_for_response()
        if st.deck:
            if can_draw:
                round_rect(c, deck_x - 7, mid_y - 9, deck_x + cw + 11, mid_y + ch + 7, 18, fill="", outline=GOLD,
                           width=3, tags=("deck", "table"))
            for i in range(min(3, len(st.deck))):
                self._card(deck_x + 2 * i, mid_y - 2 * i, None, cw, ("deck", "table"))
            c.tag_bind("deck", "<Button-1>", lambda _e: self.draw_card())
        else:
            self._empty_slot(deck_x, mid_y)
        self._label(deck_x + cw / 2, mid_y + ch + 18, f"Mazo · {len(st.deck)}" if st.deck else "Mazo vacío")

        # Descarte.
        if st.discard:
            self._card(L["discard_x"], mid_y, st.discard[-1], cw, "table", dim=True)
        else:
            self._empty_slot(L["discard_x"], mid_y)
        self._label(L["discard_x"] + cw / 2, mid_y + ch + 18, f"Descarte · {len(st.discard)}")

        # Cartas en juego.
        slots = (("cpu", L["cpu_slot_x"], st.table_cpu, "CPU"), ("player", L["player_slot_x"], st.table_player, "Tú"))
        for name, x, card, title in slots:
            if card is not None and name not in self.hidden_slots and not st.lead_taken:
                if self.winner_slot == name:
                    round_rect(c, x - 6, mid_y - 6, x + cw + 6, mid_y + ch + 6, 18, fill="", outline=GOLD, width=4,
                               tags="table")
                self._card(x, mid_y, card, cw, "table")
            else:
                self._empty_slot(x, mid_y)
            self._label(x + cw / 2, mid_y + ch + 18, title, color=TEXT, bold=True)

        # Mensaje y acciones.
        self._label(cx, L["banner_y"] - 18, self.message, size=16, color=TEXT, bold=True)
        if not self.busy and st.match_result is None:
            if can_draw:
                self._button(cx, L["banner_y"], "Robar carta  (D)", "btn_draw", self.draw_card, primary=True)
            elif self.engine.player_must_take_lead():
                self._button(cx, L["banner_y"], "Tomar la carta  (Enter)", "btn_take", self.take_card, primary=True)
            elif self._waiting_for_card():
                self._button(cx, L["banner_y"], "Sugerencia  (S)", "btn_hint", self.suggest, primary=False)

        self._draw_hand()
        if self.show_result and st.match_result is not None:
            self._draw_result()
        self._refresh_chrome()

    def _draw_hand(self) -> None:
        st = self.engine.state
        L = self._layout
        c = self.canvas
        c.delete("hand")
        hand = st.player_hand
        n = len(hand)
        cw, ch = L["cw"], L["ch"]
        playable = self._playable_indexes()
        following_suit = self._waiting_for_card() and st.table_cpu is not None

        self._label(24, L["hand_y"] - 16, f"Tu mano · {n} carta{'s' if n != 1 else ''}", size=13, color=TEXT,
                    bold=True, anchor="w", tags="hand")
        self._hand_boxes = []
        if n:
            step = min(cw + 12, (L["w"] - 48 - cw) / max(1, n - 1))
            x0 = L["cx"] - (step * (n - 1) + cw) / 2
            for i, card in enumerate(hand):
                x = int(x0 + step * i)
                lifted = i in playable and (i == self.hover_index or i == self.hint_index)
                y = L["hand_y"] - (16 if lifted else 0)
                if i == self.hint_index:
                    round_rect(c, x - 5, y - 5, x + cw + 5, y + ch + 5, 16, fill="", outline=GOLD, width=4, tags="hand")
                self._card(x, y, card, cw, "hand", dim=following_suit and i not in playable)
                self._hand_boxes.append((x, y))
        if c.find_withtag("overlay"):
            c.tag_raise("overlay")

    def _draw_result(self) -> None:
        L = self._layout
        c = self.canvas
        st = self.engine.state
        title, subtitle = self.RESULT_TEXT[st.match_result]  # type: ignore[index]
        # El punteado (stipple) no funciona en macOS: el velo es una imagen semitransparente.
        self._overlay_image = ImageTk.PhotoImage(Image.new("RGBA", (L["w"], L["h"]), (4, 18, 12, 165)))
        c.create_image(0, 0, image=self._overlay_image, anchor="nw", tags="overlay")
        cx, cy = L["cx"], L["h"] // 2
        round_rect(c, cx - 240, cy - 120, cx + 240, cy + 120, 28, fill=PANEL, outline=GOLD, width=2, tags="overlay")
        c.create_text(cx, cy - 66, text=title, fill=GOLD, font=(FONT, 30, "bold"), tags="overlay")
        c.create_text(cx, cy - 22, text=subtitle, fill=TEXT, font=(FONT, 14), tags="overlay")
        opener = "tú" if self.engine.player_starts_next else "la CPU"
        c.create_text(cx, cy + 6, text=f"La próxima partida la abre {opener}.", fill=MUTED, font=(FONT, 12),
                      tags="overlay")
        round_rect(c, cx - 110, cy + 44, cx + 110, cy + 84, 18, fill=GOLD, outline="", tags=("overlay", "btn_again"))
        c.create_text(cx, cy + 64, text="Nueva partida  (N)", fill=INK, font=(FONT, 14, "bold"),
                      tags=("overlay", "btn_again"))
        c.tag_bind("btn_again", "<Button-1>", lambda _e: self.request_new_match())
        c.tag_bind("btn_again", "<Enter>", lambda _e: c.configure(cursor="hand2"))
        c.tag_bind("btn_again", "<Leave>", lambda _e: c.configure(cursor=""))

    def _refresh_chrome(self) -> None:
        st = self.engine.state
        self.score_label.configure(text=f"Tú {st.victories}   ·   CPU {st.defeats}   ·   Empates {st.draws}")
        for name, pill in self.mode_pills.items():
            pill.set_selected(name == self.mode)
        self.mode_title.configure(text="Modo IA" if self.mode == AI_MODE else f"Modo {self.mode.capitalize()}")
        self.mode_text.configure(text=CPU_MODES[self.mode])
        for name, pill in self.tab_pills.items():
            pill.set_selected(name == self.sidebar_tab)
        if self.sidebar_tab == "historial" and self._history_shown != len(st.history):
            self._render_side()

    def _show_tab(self, tab: str) -> None:
        self.sidebar_tab = tab
        self._render_side()
        self._refresh_chrome()

    def _render_side(self) -> None:
        text = self.side_text
        st = self.engine.state
        text.configure(state="normal")
        text.delete("1.0", tk.END)
        if self.sidebar_tab == "reglas":
            self._history_shown = -1
            for line in RULES_TEXT.split("\n"):
                text.insert(tk.END, line + "\n", "title" if line in RULES_TITLES else "")
        else:
            self._history_shown = len(st.history)
            if not st.history:
                text.insert(tk.END, "Todavía no se ha jugado ninguna carta.", "muted")
            for line in st.history:
                if line.startswith("Resultado de baza: "):
                    text.insert(tk.END, line.removeprefix("Resultado de baza: ") + "\n", "result")
                else:
                    text.insert(tk.END, line + "\n")
            text.see(tk.END)
        text.configure(state="disabled")

    # ---------------------------------------------------------------- eventos

    def _on_resize(self, _event: tk.Event) -> None:
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(40, self._after_resize)

    def _after_resize(self) -> None:
        self._resize_job = None
        self.refresh()

    def _hand_index_at(self, x: int, y: int) -> Optional[int]:
        L = self._layout
        for i in range(len(self._hand_boxes) - 1, -1, -1):
            bx, by = self._hand_boxes[i]
            if bx <= x <= bx + L["cw"] and by <= y <= by + L["ch"] + 16:
                return i
        return None

    def _set_hover(self, index: Optional[int]) -> None:
        if index == self.hover_index:
            return
        if index is None:
            self.canvas.configure(cursor="")
        self.hover_index = index
        if self._layout:
            self._draw_hand()

    def _on_motion(self, event: tk.Event) -> None:
        if not self._layout or self.show_result:
            return
        index = self._hand_index_at(event.x, event.y)
        if index is not None:
            self.canvas.configure(cursor="hand2" if index in self._playable_indexes() else "")
        self._set_hover(index)

    def _on_click(self, event: tk.Event) -> None:
        if not self._layout or self.show_result:
            return
        index = self._hand_index_at(event.x, event.y)
        if index is not None:
            self.play_card(index)

    # ------------------------------------------------------------- animación

    def _fly(self, card: Optional[Card], width: int, start: tuple[float, float], end: tuple[float, float],
             done: Callable[[], None]) -> None:
        """Mueve una carta por la mesa y llama a `done` al llegar."""
        image = self.images.get(card, width)
        steps = 9

        def step(i: int, item: Optional[int]) -> None:
            if item is not None:
                self.canvas.delete(item)
            if i > steps:
                done()
                return
            t = 1 - (1 - i / steps) ** 2
            x = start[0] + (end[0] - start[0]) * t
            y = start[1] + (end[1] - start[1]) * t
            new_item = self.canvas.create_image(x, y, image=image, anchor="nw", tags="fly")
            self._queue(16, lambda: step(i + 1, new_item))

        step(1, None)

    def _slot_pos(self, name: str) -> tuple[int, int]:
        L = self._layout
        return (L["cpu_slot_x"] if name == "cpu" else L["player_slot_x"], L["mid_y"])

    def _land_on_slot(self, name: str, card: Card, start: tuple[float, float], then: Callable[[], None]) -> None:
        """La carta ya está en la mesa para el motor: la oculta, la hace volar y la muestra al llegar."""
        self.hidden_slots.add(name)
        self.refresh()

        def done() -> None:
            self.hidden_slots.discard(name)
            self.refresh()
            then()

        self._fly(card, self._layout["cw"], start, self._slot_pos(name), done)

    # ------------------------------------------------------------------ flujo

    def request_new_match(self, mode: Optional[str] = None) -> None:
        """Nueva partida (opcionalmente en otro modo); pide confirmación si hay una a medias."""
        if self._in_progress():
            question = "Hay una partida en curso. ¿Empezar otra?"
            if not messagebox.askyesno("Nueva partida", question, parent=self.root):
                return
        if mode is not None:
            mode = normalize_mode(mode)
            if mode == AI_MODE and not self._ensure_ai_server():
                return
            self.mode = mode
        self.new_match()

    # ------------------------------------------------------------ IA por MCP

    def _ensure_ai_server(self) -> bool:
        """Arranca (una vez) el servidor MCP que deja a una IA externa controlar a la CPU."""
        if self.mcp_server is not None:
            return True
        from .mcp_server import start_ai_control

        try:
            self.bridge, self.mcp_server = start_ai_control(self.mcp_port)
        except Exception as exc:
            self.bridge = None
            messagebox.showerror("IA (MCP) no disponible", str(exc), parent=self.root)
            return False
        self.root.title(f"Quinquis - CPU controlada por IA ({self.mcp_server.url})")
        return True

    def _ai_choice_or_wait(self, kind: RequestKind, retry: Callable[[], None]) -> tuple[bool, Optional[int]]:
        """Pide la jugada a la IA. Devuelve (listo, índice).

        Mientras la IA no conteste programa otro intento y devuelve (False, None). Si se
        agota la espera devuelve (True, None): la CPU juega sola, como en modo Normal.
        """
        bridge = self.bridge
        assert bridge is not None
        choice = bridge.poll_choice()
        if choice is not None:
            return True, choice
        if not bridge.waiting_for_ai:
            bridge.request(kind, cpu_view(self.engine))
        remaining = bridge.seconds_until_fallback()
        if remaining is not None and remaining <= 0:
            bridge.cancel_request()
            return True, None
        url = self.mcp_server.url if self.mcp_server is not None else ""
        seconds = int(remaining or 0) + 1
        if bridge.ai_connected:
            message = f"La IA está pensando…  (jugará sola la CPU en {seconds} s)"
        else:
            message = f"Ninguna IA conectada a {url}.  La CPU jugará sola en {seconds} s."
        if message != self.message:
            self.message = message
            self.refresh()
        self._queue(200, retry)
        return False, None

    def new_match(self) -> None:
        self._cancel_jobs()
        self.busy = False
        self.hint_index = None
        self.hover_index = None
        self.winner_slot = None
        self.show_result = False
        self.hidden_slots.clear()
        if self.bridge is not None:
            self.bridge.new_match()
        self.engine.new_match(mode=self.mode)
        self._history_shown = -1
        self._begin_trick()

    def _begin_trick(self) -> None:
        engine = self.engine
        st = engine.state
        self.hint_index = None
        self.winner_slot = None

        if engine.check_match_end():
            self.busy = False
            self.show_result = True
            self.message = ""
            self.refresh()
            return

        first = not st.history
        notice = "  El abuelo te ve la mano." if first and self.mode == "abuelo" else ""
        if st.turn_player:
            self.busy = False
            self.message = ("Empiezas tú: elige una carta." if first else "Te toca salir: elige una carta.") + notice
            self.refresh()
            return

        self.busy = True
        self.message = ("Empieza la CPU, que ganó la partida anterior." if first else "Sale la CPU…") + notice
        self.refresh()
        self._queue(900 if first else 500, self._cpu_leads)

    def _cpu_leads(self) -> None:
        engine = self.engine
        L = self._layout
        index: Optional[int] = None
        if self.mode == AI_MODE and self.bridge is not None:
            ready, index = self._ai_choice_or_wait("salir", self._cpu_leads)
            if not ready:
                return
        card = engine.lead_by_cpu(index)
        self.message = f"La CPU sale con {card.valor} de {card.palo}."

        def landed() -> None:
            self.busy = False
            suit = card.palo
            if engine.player_can_draw_for_response():
                self.message = f"No tienes {suit}: roba del mazo."
            elif engine.player_must_take_lead():
                self.message = f"No tienes {suit} y no queda mazo: te llevas la carta."
            else:
                self.message = f"La CPU sale con {card.valor} de {suit}. Responde con {suit}."
            self.refresh()

        self._land_on_slot("cpu", card, (L["cx"] - L["sw"] / 2, L["cpu_y"]), landed)

    def play_card(self, index: int) -> None:
        engine = self.engine
        st = engine.state
        if index not in self._playable_indexes():
            if self._waiting_for_card() and index < len(st.player_hand) and st.table_cpu is not None:
                self.message = f"Debes responder con {st.table_cpu.palo}."
                self.refresh()
            return

        L = self._layout
        start = self._hand_boxes[index] if index < len(self._hand_boxes) else (L["cx"], L["hand_y"])
        leading = not engine.trick_in_progress()
        try:
            card = engine.lead_by_player(index) if leading else engine.respond_by_player(index)
        except ValueError as exc:
            self.message = str(exc)
            self.refresh()
            return

        self.busy = True
        self.hint_index = None
        self.hover_index = None
        self.message = f"{'Sales' if leading else 'Respondes'} con {card.valor} de {card.palo}."
        if leading:
            self._land_on_slot("player", card, start, lambda: self._queue(450, self._cpu_responds))
        else:
            self._land_on_slot("player", card, start, lambda: self._queue(350, self._finish_trick))

    def _cpu_responds(self) -> None:
        L = self._layout
        index: Optional[int] = None
        if self.mode == AI_MODE and self.bridge is not None and self.engine.cpu_legal_moves():
            ready, index = self._ai_choice_or_wait("responder", self._cpu_responds)
            if not ready:
                return
        drawn, card, responded = self.engine.respond_by_cpu(index)
        robo = f" tras robar {len(drawn)}" if drawn else ""
        if not responded or card is None:
            self.message = f"La CPU no tiene ese palo{robo} y se lleva tu carta."
            self.refresh()
            self._queue(1100, self._finish_trick)
            return
        self.message = f"La CPU responde con {card.valor} de {card.palo}{robo}."
        self._land_on_slot(
            "cpu", card, (L["cx"] - L["sw"] / 2, L["cpu_y"]), lambda: self._queue(350, self._finish_trick)
        )

    def _finish_trick(self) -> None:
        summary = self.engine.resolve_trick()
        if not summary.lead_taken:
            self.winner_slot = "player" if summary.winner == "Jugador" else "cpu"
        self.message = summary.note
        self.refresh()
        self._queue(1000, self._end_trick)

    def _end_trick(self) -> None:
        self.engine.clear_table()
        self._begin_trick()

    def draw_card(self) -> None:
        engine = self.engine
        if self.busy or not engine.player_can_draw_for_response():
            return
        L = self._layout
        self.busy = True
        self.refresh()

        def arrived() -> None:
            card = engine.draw_one_for_player_response()
            suit = engine.state.table_cpu.palo if engine.state.table_cpu else ""
            self.busy = False
            name = f"{card.valor} de {card.palo}"
            if card.palo == suit:
                self.message = f"Robas {name}. Ya puedes responder."
            elif engine.player_must_take_lead():
                self.message = f"Robas {name}. Mazo agotado sin {suit}: te llevas la carta."
            else:
                self.message = f"Robas {name}. Sigue robando hasta encontrar {suit}."
            self.refresh()

        self._fly(None, L["cw"], (L["deck_x"], L["mid_y"]), (L["cx"] - L["cw"] / 2, L["hand_y"]), arrived)

    def take_card(self) -> None:
        engine = self.engine
        if self.busy or not engine.player_must_take_lead():
            return
        card = engine.player_cannot_respond_take_lead()
        self.busy = True
        self.message = f"Te llevas {card.valor} de {card.palo}."
        self.refresh()
        self._queue(800, self._finish_trick)

    def suggest(self) -> None:
        if not self._waiting_for_card():
            return
        self.hint_index = self.engine.suggest_player_move()
        if self.hint_index is not None:
            card = self.engine.state.player_hand[self.hint_index]
            self.message = f"Sugerencia: {card.valor} de {card.palo}."
        self.refresh()

    def move_selection(self, step: int) -> None:
        """Flechas: marca la carta jugable anterior o siguiente (Enter la juega). Sirve con cualquier
        número de cartas, también cuando la mano pasa de las diez que cubren los números."""
        playable = sorted(self._playable_indexes())
        if not playable:
            return
        if self.hint_index in playable:
            position = (playable.index(self.hint_index) + step) % len(playable)
        else:
            position = 0 if step > 0 else -1
        self.hint_index = playable[position]
        card = self.engine.state.player_hand[self.hint_index]
        self.message = f"{card.valor} de {card.palo}: pulsa Enter para jugarla."
        self.refresh()

    def confirm(self) -> None:
        """Enter: toma la carta si no hay otra opción, juega la marcada o pide sugerencia."""
        if self.busy:
            return
        if self.engine.state.match_result is not None:
            if self.show_result:
                self.request_new_match()
        elif self.engine.player_must_take_lead():
            self.take_card()
        elif self.hint_index is not None:
            self.play_card(self.hint_index)
        else:
            self.suggest()

    def run(self) -> None:
        self.root.mainloop()


def run_gui(mode: CpuMode = "normal", mcp_port: Optional[int] = None) -> None:
    QuinquisGUI(mode=mode, mcp_port=mcp_port).run()
