from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from PIL import Image, ImageTk

from .ai_bridge import CpuBridge, RequestKind, cpu_view
from .engine import GameEngine
from .models import Card, CpuMode

try:
    import resvg_py
except Exception:  # pragma: no cover - fallback at runtime
    resvg_py = None


class SvgCardDeck:
    def __init__(self, assets_root: Path) -> None:
        self.assets_root = assets_root
        self.cache: dict[tuple[str, int, int], ImageTk.PhotoImage] = {}

    @property
    def available(self) -> bool:
        return resvg_py is not None and self.assets_root.exists()

    def _card_svg_path(self, card: Card) -> Path:
        suit_map = {
            "Espadas": "swords",
            "Bastos": "clubs",
            "Copas": "cups",
            "Oros": "coins",
        }
        rank_map = {
            "As": 1,
            "2": 2,
            "3": 3,
            "4": 4,
            "5": 5,
            "6": 6,
            "7": 7,
            "Sota": 10,
            "Caballo": 11,
            "Rey": 12,
        }
        return self.assets_root / f"card_{suit_map[card.palo]}_{rank_map[card.valor]:02d}.svg"

    def get_image(self, card: Card | None, width: int, height: int, *, back: bool = False) -> ImageTk.PhotoImage:
        key_id = "back" if back else (str(card) if card else "empty")
        key = (key_id, width, height)
        cached = self.cache.get(key)
        if cached is not None:
            return cached

        if back:
            svg_path = self.assets_root / "card_back.svg"
        elif card is not None:
            svg_path = self._card_svg_path(card)
        else:
            image = Image.new("RGBA", (width, height), "#f9fafb")
            tk_img = ImageTk.PhotoImage(image)
            self.cache[key] = tk_img
            return tk_img

        if not svg_path.exists() or resvg_py is None:
            image = Image.new("RGBA", (width, height), "#f9fafb")
            tk_img = ImageTk.PhotoImage(image)
            self.cache[key] = tk_img
            return tk_img

        png_bytes = resvg_py.svg_to_bytes(
            svg_path=str(svg_path),
            width=width,
            height=height,
            background="white",
        )
        image = Image.open(BytesIO(png_bytes)).convert("RGBA")
        flat = Image.new("RGBA", image.size, "white")
        flat.alpha_composite(image)
        tk_img = ImageTk.PhotoImage(flat)
        self.cache[key] = tk_img
        return tk_img


class QuinquisGUI:
    TABLE_CARD_W_MAX = 170
    TABLE_CARD_W_MIN = 72
    TABLE_CARD_RATIO = 1.41
    PLAYER_MAX_COLS = 8
    CPU_MINI_CARD_W_MAX = 72
    CPU_MINI_CARD_W_MIN = 30
    DISPLAY_TO_ENGINE_MODE: dict[str, CpuMode] = {
        "Normal": "normal",
        "Agresivo": "agresivo",
        "Defensivo": "defensivo",
        "Abuelo": "abuelo",
        "IA (MCP)": "ia",
    }

    def __init__(self, mode: CpuMode = "normal", mcp_port: int | None = None) -> None:
        self.engine = GameEngine()
        self.mode: CpuMode = mode
        self.mcp_port = mcp_port
        self.bridge: CpuBridge | None = None
        self.mcp_server = None
        self.engine.new_match(mode=self.mode, player_starts=True)

        self.root = tk.Tk()
        self.root.title("Quinquis - GUI con cartas SVG")
        self.root.geometry("1150x780")
        self.root.minsize(980, 660)

        self.status = tk.StringVar()
        self.turn_info = tk.StringVar()
        self.info = tk.StringVar(value="Listo.")
        self.mode_var = tk.StringVar(value=self._display_mode_from_engine_mode(self.mode))

        self.selected_index: int | None = None
        self.busy = False
        self._hand_render_job: str | None = None
        self._cpu_mini_render_job: str | None = None
        self._last_root_size: tuple[int, int] | None = None
        self._last_table_key: tuple[int, Card | None, Card | None] | None = None
        self._last_cpu_mini_key: tuple[int, int, int] | None = None
        self._last_player_hand_key: tuple[int, int, int] | None = None
        self._last_combo_key: tuple[Card | None, Card | None] | None = None
        self._last_discard_card: Card | None = None
        self._engine_history_seen = 0
        self._history_entries: list[str] = []
        self._phase_jobs: list[str] = []

        project_root = Path(__file__).resolve().parent.parent
        self.deck = SvgCardDeck(project_root / "assets" / "spanish-playing-cards-svg")

        if not self.deck.available:
            messagebox.showwarning(
                "Cartas SVG no disponibles",
                "No se encontró resvg_py o assets/spanish-playing-cards-svg.\n"
                "La GUI necesita esos recursos para mostrar cartas reales.",
            )

        top = tk.Frame(self.root)
        top.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(top, text="Modo CPU:").pack(side="left")
        self.mode_box = ttk.Combobox(
            top,
            textvariable=self.mode_var,
            values=tuple(self.DISPLAY_TO_ENGINE_MODE),
            state="readonly",
            width=11,
        )
        self.mode_box.pack(side="left", padx=(6, 8))

        tk.Button(top, text="Nueva partida", command=self.new_match).pack(side="left")
        self.play_btn = tk.Button(top, text="Jugar seleccionada", command=self.play_selected)
        self.play_btn.pack(side="left", padx=8)
        self.draw_btn = tk.Button(top, text="Robar carta", command=self.draw_one_card_for_response)
        self.draw_btn.pack(side="left")

        tk.Label(self.root, textvariable=self.status, anchor="w", justify="left").pack(fill="x", padx=10, pady=(0, 4))
        tk.Label(self.root, textvariable=self.turn_info, anchor="w", justify="left", fg="#1e3a8a").pack(
            fill="x", padx=10, pady=(0, 8)
        )

        self.mid = tk.Frame(self.root)
        self.mid.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.mid.columnconfigure(0, weight=4)
        self.mid.columnconfigure(1, weight=2)
        self.mid.rowconfigure(0, weight=1)

        self.center = tk.Frame(self.mid)
        self.center.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.center.columnconfigure(0, weight=2)
        self.center.columnconfigure(1, weight=4)
        self.center.columnconfigure(2, weight=3)
        self.center.rowconfigure(1, weight=1)
        self.center.rowconfigure(2, weight=1)
        tk.Label(self.center, text="Mesa").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))

        self.left_box = tk.LabelFrame(self.center, text="Mazo / Descarte", padx=8, pady=8)
        self.left_box.grid(row=1, column=0, rowspan=2, sticky="nsew", padx=(0, 8))
        self.left_box.columnconfigure(0, weight=1)
        self.deck_label = tk.Label(self.left_box, bg="#e5e7eb", cursor="hand2")
        self.deck_label.grid(row=0, column=0, pady=(4, 2))
        self.deck_label.bind("<Double-Button-1>", lambda _e: self.draw_one_card_for_response())
        tk.Label(self.left_box, text="Doble clic para robar").grid(row=1, column=0, pady=(0, 8))
        self.deck_count_label = tk.Label(self.left_box, text="Mazo: 0")
        self.deck_count_label.grid(row=2, column=0, pady=(0, 8))
        tk.Label(self.left_box, text="Descarte").grid(row=3, column=0, pady=(0, 4))
        self.discard_label = tk.Label(self.left_box, bg="#e5e7eb")
        self.discard_label.grid(row=4, column=0, pady=(0, 8))
        self.cpu_count_label = tk.Label(self.left_box, text="CPU: 0 cartas")
        self.cpu_count_label.grid(row=5, column=0, sticky="w")

        self.table_box = tk.LabelFrame(self.center, text="Mesa principal", padx=8, pady=8)
        self.table_box.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(0, 8))
        self.table_box.columnconfigure(0, weight=1)
        self.table_box.columnconfigure(1, weight=1)
        self.table_box.rowconfigure(1, weight=1)

        player_table_box = tk.Frame(self.table_box)
        player_table_box.grid(row=0, column=0, sticky="n")
        tk.Label(player_table_box, text="Jugador").pack()
        self.player_table_label = tk.Label(player_table_box, bg="#e5e7eb")
        self.player_table_label.pack()

        cpu_table_box = tk.Frame(self.table_box)
        cpu_table_box.grid(row=0, column=1, sticky="n")
        tk.Label(cpu_table_box, text="CPU").pack()
        self.cpu_table_label = tk.Label(cpu_table_box, bg="#e5e7eb")
        self.cpu_table_label.pack()

        combo_bar = tk.Frame(self.table_box)
        combo_bar.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        combo_bar.columnconfigure(0, weight=1)
        self.combo_a_label = tk.Label(combo_bar, text="A: en juego", bg="#f3f4f6", anchor="w", padx=6, pady=6)
        self.combo_a_label.grid(row=0, column=0, sticky="nsew")

        self.cpu_hand_box = tk.LabelFrame(self.center, text="Mano CPU (boca abajo)", padx=8, pady=8)
        self.cpu_hand_box.grid(row=1, column=2, rowspan=2, sticky="nsew")
        self.cpu_hand_box.columnconfigure(0, weight=1)
        self.cpu_hand_box.rowconfigure(0, weight=1)

        self.cpu_mini_canvas = tk.Canvas(self.cpu_hand_box, bg="#e5e7eb", highlightthickness=0)
        self.cpu_mini_canvas.grid(row=0, column=0, sticky="nsew")
        self.cpu_mini_canvas.configure(height=250)
        self.cpu_mini_scroll = tk.Scrollbar(self.cpu_hand_box, orient="vertical", command=self.cpu_mini_canvas.yview)
        self.cpu_mini_scroll.grid(row=0, column=1, sticky="ns")
        self.cpu_mini_canvas.configure(yscrollcommand=self.cpu_mini_scroll.set)
        self.cpu_hand_mini_frame = tk.Frame(self.cpu_mini_canvas, bg="#e5e7eb", padx=8, pady=8)
        self.cpu_mini_window = self.cpu_mini_canvas.create_window((0, 0), window=self.cpu_hand_mini_frame, anchor="nw")
        self.cpu_hand_mini_frame.bind("<Configure>", self._on_cpu_mini_frame_configure)
        self.cpu_mini_canvas.bind("<Configure>", self._on_cpu_mini_canvas_configure)

        self.sidebar = tk.Frame(self.mid)
        self.sidebar.grid(row=0, column=1, sticky="nsew")
        self.sidebar.columnconfigure(0, weight=1)
        self.sidebar.rowconfigure(0, weight=1)
        self.sidebar_tabs = ttk.Notebook(self.sidebar)
        self.sidebar_tabs.grid(row=0, column=0, sticky="nsew")

        history_tab = tk.Frame(self.sidebar_tabs)
        history_tab.columnconfigure(0, weight=1)
        history_tab.rowconfigure(0, weight=1)
        self.history_text = tk.Text(history_tab, wrap="word", state="disabled")
        self.history_text.grid(row=0, column=0, sticky="nsew")
        history_scroll = tk.Scrollbar(history_tab, command=self.history_text.yview)
        history_scroll.grid(row=0, column=1, sticky="ns")
        self.history_text.configure(yscrollcommand=history_scroll.set)
        self.sidebar_tabs.add(history_tab, text="Historial")

        help_tab = tk.Frame(self.sidebar_tabs, padx=8, pady=8)
        help_tab.columnconfigure(0, weight=1)
        help_tab.rowconfigure(0, weight=1)
        tk.Label(
            help_tab,
            justify="left",
            anchor="nw",
            text=(
                "Reglas rapidas\n\n"
                "- Debes responder con el mismo palo.\n"
                "- Si no tienes palo, roba de una en una.\n"
                "- Si no queda mazo y no puedes responder, tomas la carta lider.\n\n"
                "Atajos\n"
                "N: nueva partida\nD: robar\nEnter: jugar\nEsc: limpiar"
            ),
        ).grid(row=0, column=0, sticky="nsew")
        self.sidebar_tabs.add(help_tab, text="Ayuda")

        self.bottom = tk.Frame(self.root)
        self.bottom.pack(fill="x", padx=10, pady=(0, 8))
        self.bottom.pack_propagate(False)
        self.bottom.columnconfigure(0, weight=1)
        self.bottom.columnconfigure(1, weight=8)
        self.bottom.columnconfigure(2, weight=1)
        self.bottom.rowconfigure(1, weight=1)

        tk.Label(self.bottom, text="Tu mano").grid(row=0, column=1, sticky="w", pady=(0, 4))
        self.selection_label = tk.Label(self.bottom, text="Seleccionadas: 0 | Cartas: 0")
        self.selection_label.grid(row=0, column=1, sticky="e", pady=(0, 4))

        hand_outer = tk.Frame(self.bottom, bg="#e5e7eb")
        hand_outer.grid(row=1, column=1, sticky="nsew")
        hand_outer.rowconfigure(0, weight=1)
        hand_outer.columnconfigure(0, weight=1)

        self.player_hand_canvas = tk.Canvas(hand_outer, bg="#e5e7eb", highlightthickness=0)
        self.player_hand_canvas.grid(row=0, column=0, sticky="nsew")

        hand_h_scroll = tk.Scrollbar(hand_outer, orient="horizontal", command=self.player_hand_canvas.xview)
        hand_h_scroll.grid(row=1, column=0, sticky="ew")
        self.player_hand_canvas.configure(xscrollcommand=hand_h_scroll.set)

        self.player_hand_frame = tk.Frame(self.player_hand_canvas, bg="#e5e7eb", padx=8, pady=8)
        self.player_hand_window = self.player_hand_canvas.create_window((0, 0), window=self.player_hand_frame, anchor="nw")
        self.player_hand_frame.bind("<Configure>", self._on_player_hand_frame_configure)
        self.player_hand_canvas.bind("<Configure>", self._on_player_hand_canvas_configure)

        side_actions = tk.Frame(self.bottom)
        side_actions.grid(row=1, column=2, sticky="nsw", padx=(8, 0))
        self.play_btn_side = tk.Button(side_actions, text="Jugar seleccionada", command=self.play_selected)
        self.play_btn_side.pack(fill="x", pady=(0, 6))
        self.draw_btn_side = tk.Button(side_actions, text="Robar", command=self.draw_one_card_for_response)
        self.draw_btn_side.pack(fill="x", pady=(0, 6))
        self.clear_btn = tk.Button(side_actions, text="Limpiar", command=self.clear_selection)
        self.clear_btn.pack(fill="x", pady=(0, 6))
        self.suggest_btn = tk.Button(side_actions, text="Sugerencia", command=self.suggest_move)
        self.suggest_btn.pack(fill="x")

        tk.Label(self.root, textvariable=self.info, anchor="w", justify="left").pack(fill="x", padx=10, pady=(0, 10))

        self._player_table_img: ImageTk.PhotoImage | None = None
        self._cpu_table_img: ImageTk.PhotoImage | None = None
        self._deck_img: ImageTk.PhotoImage | None = None
        self._discard_img: ImageTk.PhotoImage | None = None
        self._player_slots: list[dict[str, tk.Widget]] = []
        self._cpu_mini_slots: list[dict[str, tk.Widget]] = []
        self._player_empty_label = tk.Label(self.player_hand_frame, text="Sin cartas", bg="#e5e7eb")
        self._cpu_empty_label = tk.Label(self.cpu_hand_mini_frame, text="Sin cartas", bg="#e5e7eb")

        self.root.bind("<Configure>", self._on_root_resize)
        self.root.bind("<n>", lambda _e: self.new_match())
        self.root.bind("<N>", lambda _e: self.new_match())
        self.root.bind("<d>", lambda _e: self.draw_one_card_for_response())
        self.root.bind("<D>", lambda _e: self.draw_one_card_for_response())
        self.root.bind("<Return>", lambda _e: self.play_selected())
        self.root.bind("<Escape>", lambda _e: self.clear_selection())
        self._apply_responsive_layout()
        if self.mode == "ia" and not self._ensure_ai_server():
            self.mode = "normal"
            self.engine.cpu_mode = "normal"
            self.mode_var.set(self._display_mode_from_engine_mode("normal"))
        self.refresh()

    def _ensure_player_slots(self, count: int) -> None:
        while len(self._player_slots) < count:
            idx = len(self._player_slots)
            border = tk.Frame(self.player_hand_frame, bg="#9ca3af", padx=2, pady=2)
            label = tk.Label(border, cursor="hand2")
            label.pack()
            label.bind("<Button-1>", lambda _e, i=idx: self._select_card(i))
            label.bind("<Double-Button-1>", lambda _e, i=idx: self._double_click_play(i))
            self._player_slots.append({"border": border, "label": label})

    def _ensure_cpu_mini_slots(self, count: int) -> None:
        while len(self._cpu_mini_slots) < count:
            border = tk.Frame(self.cpu_hand_mini_frame, bg="#9ca3af", padx=1, pady=1)
            label = tk.Label(border)
            label.pack()
            self._cpu_mini_slots.append({"border": border, "label": label})

    def _display_mode_from_engine_mode(self, mode: CpuMode) -> str:
        if mode == "facil":
            return "Defensivo"
        for display, mapped in self.DISPLAY_TO_ENGINE_MODE.items():
            if mapped == mode:
                return display
        return "Normal"

    def _append_history_entry(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self._history_entries.append(f"{stamp} | {message}")
        if len(self._history_entries) > 800:
            self._history_entries = self._history_entries[-800:]

    def _sync_history(self) -> None:
        st = self.engine.state
        if self._engine_history_seen >= len(st.history):
            return
        for line in st.history[self._engine_history_seen :]:
            self._append_history_entry(line)
        self._engine_history_seen = len(st.history)

    def _render_history(self) -> None:
        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", tk.END)
        if self._history_entries:
            self.history_text.insert(tk.END, "\n".join(self._history_entries))
        else:
            self.history_text.insert(tk.END, "(Vacio)")
        self.history_text.see(tk.END)
        self.history_text.configure(state="disabled")

    def _queue_phase(self, delay_ms: int, callback: Callable[[], None]) -> None:
        job = self.root.after(delay_ms, lambda: self._run_phase_job(job, callback))
        self._phase_jobs.append(job)

    def _run_phase_job(self, job: str, callback: Callable[[], None]) -> None:
        if job in self._phase_jobs:
            self._phase_jobs.remove(job)
        callback()

    def _cancel_phase_jobs(self) -> None:
        for job in self._phase_jobs:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        self._phase_jobs.clear()

    def _apply_responsive_layout(self) -> None:
        width = max(980, self.root.winfo_width())
        height = max(660, self.root.winfo_height())

        bottom_h = max(180, int(height * 0.30))
        self.bottom.configure(height=bottom_h)

        self.mid.columnconfigure(0, weight=5, minsize=max(580, int(width * 0.60)))
        self.mid.columnconfigure(1, weight=2, minsize=max(260, int(width * 0.24)))

        self.center.columnconfigure(0, weight=3, minsize=max(150, int(width * 0.14)))
        self.center.columnconfigure(1, weight=4, minsize=max(300, int(width * 0.26)))
        self.center.columnconfigure(2, weight=4, minsize=max(260, int(width * 0.23)))

        self.bottom.columnconfigure(1, weight=8, minsize=max(500, int(width * 0.70)))
        self.bottom.columnconfigure(2, weight=2, minsize=max(165, int(width * 0.14)))

        self.cpu_mini_canvas.configure(height=max(150, int(height * 0.34)))

    def _on_player_hand_frame_configure(self, _event: tk.Event) -> None:
        self._layout_player_hand_window()

    def _on_player_hand_canvas_configure(self, event: tk.Event) -> None:
        self.player_hand_canvas.itemconfig(self.player_hand_window, height=event.height)
        self._layout_player_hand_window()
        self._schedule_player_hand_render()

    def _layout_player_hand_window(self) -> None:
        canvas_w = max(1, self.player_hand_canvas.winfo_width())
        frame_w = max(1, self.player_hand_frame.winfo_reqwidth())
        x = max(0, (canvas_w - frame_w) // 2)
        self.player_hand_canvas.coords(self.player_hand_window, x, 0)
        total_w = max(canvas_w, x + frame_w)
        total_h = max(self.player_hand_canvas.winfo_height(), self.player_hand_frame.winfo_reqheight())
        self.player_hand_canvas.configure(scrollregion=(0, 0, total_w, total_h))

    def _on_cpu_mini_frame_configure(self, _event: tk.Event) -> None:
        self.cpu_mini_canvas.configure(scrollregion=self.cpu_mini_canvas.bbox("all"))

    def _on_cpu_mini_canvas_configure(self, event: tk.Event) -> None:
        self.cpu_mini_canvas.itemconfig(self.cpu_mini_window, width=event.width)
        self._schedule_cpu_mini_render()

    def _on_root_resize(self, _event: tk.Event) -> None:
        if _event.widget is not self.root:
            return
        size = (self.root.winfo_width(), self.root.winfo_height())
        if size == self._last_root_size:
            return
        self._last_root_size = size
        self._apply_responsive_layout()
        self._schedule_player_hand_render()
        self._schedule_cpu_mini_render()
        self._render_table()
        self._render_deck_discard()
        self._render_combo_info()

    def _schedule_player_hand_render(self) -> None:
        if self._hand_render_job is not None:
            self.root.after_cancel(self._hand_render_job)
        self._hand_render_job = self.root.after(30, self._render_player_hand)

    def _schedule_cpu_mini_render(self) -> None:
        if self._cpu_mini_render_job is not None:
            self.root.after_cancel(self._cpu_mini_render_job)
        self._cpu_mini_render_job = self.root.after(30, self._render_cpu_mini_hand)

    def _update_turn_info(self) -> None:
        st = self.engine.state
        if st.table_player is None and st.table_cpu is None:
            self.turn_info.set("Mano: Jugador" if st.turn_player else "Mano: CPU")
            return
        if st.table_player is not None and st.table_cpu is None:
            self.turn_info.set("CPU está respondiendo...")
            return
        if st.table_cpu is not None and st.table_player is None:
            self.turn_info.set("Tu respuesta")
            return
        self.turn_info.set("Resolviendo baza...")

    def _render_table(self) -> None:
        st = self.engine.state
        table_w = max(260, self.table_box.winfo_width())
        table_h = max(220, self.table_box.winfo_height())
        card_w = min(int(table_w * 0.30), int(table_h * 0.48 / self.TABLE_CARD_RATIO))
        card_w = max(self.TABLE_CARD_W_MIN, min(self.TABLE_CARD_W_MAX, card_w))
        card_h = int(card_w * self.TABLE_CARD_RATIO)
        key = (card_w, st.table_player, st.table_cpu)
        if key == self._last_table_key:
            return

        self._player_table_img = self.deck.get_image(st.table_player, card_w, card_h)
        self.player_table_label.configure(image=self._player_table_img)

        self._cpu_table_img = self.deck.get_image(st.table_cpu, card_w, card_h)
        self.cpu_table_label.configure(image=self._cpu_table_img)
        self._last_table_key = key

    def _render_deck_discard(self) -> None:
        st = self.engine.state
        panel_w = max(120, self.left_box.winfo_width())
        card_w = int(panel_w * 0.58)
        card_w = max(52, min(108, card_w))
        card_h = int(card_w * 1.45)
        self._deck_img = self.deck.get_image(None, card_w, card_h, back=True)
        self.deck_label.configure(image=self._deck_img)
        self.deck_count_label.configure(text=f"Mazo: {len(st.deck)}")
        self.cpu_count_label.configure(text=f"CPU: {len(st.cpu_hand)} cartas")

        self._discard_img = self.deck.get_image(self._last_discard_card, card_w, card_h)
        self.discard_label.configure(image=self._discard_img)

    def _render_combo_info(self) -> None:
        st = self.engine.state
        key = (st.table_player, st.table_cpu)
        if key == self._last_combo_key:
            return
        parts = []
        if st.table_player is not None:
            parts.append(f"J: {st.table_player}")
        if st.table_cpu is not None:
            parts.append(f"CPU: {st.table_cpu}")
        self.combo_a_label.configure(text=("En juego: " + " | ".join(parts)) if parts else "En juego")
        self._last_combo_key = key

    def _render_cpu_mini_hand(self) -> None:
        self._cpu_mini_render_job = None
        count = len(self.engine.state.cpu_hand)
        canvas_w = max(180, self.cpu_mini_canvas.winfo_width())
        canvas_h = max(120, self.cpu_mini_canvas.winfo_height())
        key = (count, canvas_w, canvas_h)
        if key == self._last_cpu_mini_key:
            return

        if count == 0:
            self._cpu_empty_label.grid(row=0, column=0, sticky="w")
            for slot in self._cpu_mini_slots:
                slot["border"].grid_remove()
            self._last_cpu_mini_key = key
            return

        self._cpu_empty_label.grid_remove()
        gap = 6
        # Ancho realmente util: el frame interno tiene padding y cada slot agrega borde.
        frame_side_pad = 16  # padx=8 en cpu_hand_mini_frame
        slot_border_extra = 4  # padx=1 en frame + tolerancia
        min_card_w = 28
        max_card_w = self.CPU_MINI_CARD_W_MAX
        usable_w = max(60, canvas_w - frame_side_pad)

        # Elegimos columnas solo si la fila cabe completa; si no, bajamos columnas.
        cols = min(count, 7)
        while cols > 1:
            available = usable_w - ((cols + 1) * gap) - (cols * slot_border_extra)
            candidate_w = available // cols
            if candidate_w >= min_card_w:
                break
            cols -= 1

        available = usable_w - ((cols + 1) * gap) - (cols * slot_border_extra)
        mini_w = max(min_card_w, min(max_card_w, available // cols))
        mini_h = int(mini_w * 1.45)
        self._ensure_cpu_mini_slots(count)

        for i in range(count):
            img = self.deck.get_image(None, mini_w, mini_h, back=True)
            border = self._cpu_mini_slots[i]["border"]
            label = self._cpu_mini_slots[i]["label"]
            border.grid(row=i // cols, column=i % cols, padx=gap // 2, pady=gap // 2)
            label.configure(image=img)
            label.image = img  # type: ignore[attr-defined]

        for i in range(count, len(self._cpu_mini_slots)):
            self._cpu_mini_slots[i]["border"].grid_remove()
        self._last_cpu_mini_key = key

    def _render_player_hand(self) -> None:
        self._hand_render_job = None
        hand = self.engine.state.player_hand
        hand_sig = tuple(str(c) for c in hand)
        canvas_w = max(260, self.player_hand_canvas.winfo_width())
        key = (hash(hand_sig), canvas_w, -1 if self.selected_index is None else self.selected_index)
        if key == self._last_player_hand_key:
            return

        if not hand:
            self._player_empty_label.grid(row=0, column=0, sticky="w")
            for slot in self._player_slots:
                slot["border"].grid_remove()
            self._last_player_hand_key = key
            return

        self._player_empty_label.grid_remove()
        gap = max(6, canvas_w // 110)
        visible_cols = max(4, min(self.PLAYER_MAX_COLS, canvas_w // 120))
        cols = max(1, min(len(hand), visible_cols))
        available = canvas_w - (gap * (cols + 1))
        card_w = max(44, min(150, available // cols))
        max_by_height = int(max(140, self.player_hand_canvas.winfo_height()) * 0.78 / 1.46)
        card_w = min(card_w, max(44, max_by_height))
        card_h = int(card_w * 1.46)

        self.player_hand_frame.grid_anchor("center")

        self._ensure_player_slots(len(hand))
        for idx, card in enumerate(hand):
            img = self.deck.get_image(card, card_w, card_h)
            border = self._player_slots[idx]["border"]
            label = self._player_slots[idx]["label"]
            selected = idx == self.selected_index
            border.grid(row=0, column=idx, padx=gap // 2, pady=(0, 10) if selected else (12, 0))
            border.configure(bg="#22c55e" if selected else "#9ca3af")
            label.configure(image=img)
            label.image = img  # type: ignore[attr-defined]

        for idx in range(len(hand), len(self._player_slots)):
            self._player_slots[idx]["border"].grid_remove()
        self._last_player_hand_key = key

    def _is_waiting_for_player_card(self) -> bool:
        st = self.engine.state
        if self.busy:
            return False
        if st.table_player is None and st.table_cpu is None and st.turn_player:
            return True
        if st.table_cpu is not None and st.table_player is None:
            suit = st.table_cpu.palo
            return any(c.palo == suit for c in st.player_hand)
        return False

    def _can_player_draw(self) -> bool:
        if self.busy:
            return False
        return self.engine.player_can_draw_for_response()

    def _select_card(self, idx: int) -> None:
        self.selected_index = None if self.selected_index == idx else idx
        self.refresh()

    def _double_click_play(self, idx: int) -> None:
        self.selected_index = idx
        self.refresh()
        if self._is_waiting_for_player_card():
            self.play_selected()

    def clear_selection(self) -> None:
        self.selected_index = None
        self.info.set("Seleccion limpiada.")
        self._append_history_entry("Seleccion limpiada.")
        self.refresh()

    def suggest_move(self) -> None:
        st = self.engine.state
        if self.busy:
            self.info.set("Espera a que termine la accion actual.")
            self.refresh()
            return
        if not st.player_hand:
            self.info.set("No hay cartas para sugerir.")
            self.refresh()
            return

        suggested: int | None = None
        if st.table_cpu is not None and st.table_player is None:
            suit = st.table_cpu.palo
            for idx, card in enumerate(st.player_hand):
                if card.palo == suit:
                    suggested = idx
                    break
        elif st.table_player is None and st.table_cpu is None and st.turn_player:
            suggested = 0

        if suggested is None:
            self.info.set("Sugerencia: no hay jugada destacada ahora.")
            self._append_history_entry("Sugerencia solicitada sin resultado.")
            self.refresh()
            return

        self.selected_index = suggested
        self.info.set(f"Sugerencia: prueba con {st.player_hand[suggested]}.")
        self._append_history_entry(f"Sugerencia: {st.player_hand[suggested]}.")
        self.refresh()

    def draw_one_card_for_response(self) -> None:
        if self.busy:
            return
        try:
            card = self.engine.draw_one_for_player_response()
            suit = self.engine.state.table_cpu.palo if self.engine.state.table_cpu is not None else ""
            if card.palo == suit:
                self.info.set(f"Robas {card}. Ya puedes jugar una carta de palo {suit}.")
            else:
                self.info.set(f"Robas {card}. Aún debes robar o responder con palo {suit}.")
            self._append_history_entry(f"Robaste 1 carta: {card}.")
        except ValueError as exc:
            self.info.set(f"Jugada inválida: {exc}")
            self._append_history_entry(f"Error: {exc}")
        self.refresh()

    def refresh(self) -> None:
        st = self.engine.state
        if self.selected_index is not None and self.selected_index >= len(st.player_hand):
            self.selected_index = None

        self.status.set(
            f"Modo {self.mode.upper()} | Tu mano: {len(st.player_hand)} | CPU: {len(st.cpu_hand)} | "
            f"Mazo: {len(st.deck)} | V/D/E: {st.victories}/{st.defeats}/{st.draws}"
        )
        self._update_turn_info()
        self._render_table()
        self._render_deck_discard()
        self._render_combo_info()
        self._schedule_cpu_mini_render()
        self._schedule_player_hand_render()
        draw_state = "normal" if self._can_player_draw() else "disabled"
        self.draw_btn.configure(state=draw_state)
        self.draw_btn_side.configure(state=draw_state)
        self.selection_label.configure(text=f"Seleccionadas: {0 if self.selected_index is None else 1} | Cartas: {len(st.player_hand)}")
        self._sync_history()
        self._render_history()
        if self.bridge is not None:
            self.bridge.publish(cpu_view(self.engine))

    # ------------------------------------------------------------ IA por MCP
    def _ensure_ai_server(self) -> bool:
        """Arranca (una vez) el servidor MCP que deja a una IA controlar a la CPU."""
        if self.mcp_server is not None:
            return True
        from .mcp_server import start_ai_control

        try:
            self.bridge, self.mcp_server = start_ai_control(self.mcp_port)
        except Exception as exc:
            self.bridge = None
            messagebox.showerror("IA (MCP) no disponible", str(exc))
            return False
        self.root.title(f"Quinquis - CPU controlada por IA ({self.mcp_server.url})")
        self._append_history_entry(f"Servidor MCP escuchando en {self.mcp_server.url}")
        return True

    def _ai_choice_or_wait(self, kind: RequestKind, retry: Callable[[], None]) -> Optional[int]:
        """Devuelve la carta elegida por la IA o programa otro intento y devuelve None."""
        assert self.bridge is not None
        choice = self.bridge.poll_choice()
        if choice is not None:
            return choice
        if not self.bridge.waiting_for_ai:
            self.bridge.request(kind, cpu_view(self.engine))
            url = self.mcp_server.url if self.mcp_server is not None else ""
            self.info.set(f"Esperando a que la IA juegue ({url})...")
            self.turn_info.set("La IA está pensando...")
        self._queue_phase(200, retry)
        return None

    def new_match(self) -> None:
        self._cancel_phase_jobs()
        self.mode = self.DISPLAY_TO_ENGINE_MODE.get(self.mode_var.get(), "normal")
        self.selected_index = None
        self.busy = False
        self._last_discard_card = None
        self._last_combo_key = None
        self._engine_history_seen = 0
        self._history_entries.clear()
        if self.mode == "ia" and not self._ensure_ai_server():
            self.mode = "normal"
            self.mode_var.set(self._display_mode_from_engine_mode("normal"))
        if self.bridge is not None:
            self.bridge.new_match()
        self.engine.new_match(mode=self.mode, player_starts=True)
        self.engine.clear_table()
        self.info.set("Empieza el Jugador.")
        self._append_history_entry("Nueva partida.")
        self.refresh()

    def _cpu_lead_phase(self) -> None:
        st = self.engine.state
        if st.table_player is not None or st.table_cpu is not None or st.turn_player:
            self.busy = False
            return

        index: Optional[int] = None
        if self.mode == "ia" and self.bridge is not None:
            index = self._ai_choice_or_wait("salir", self._cpu_lead_phase)
            if index is None:
                return
        card = self.engine.lead_by_cpu(index)
        self.info.set(f"CPU sale con {card}.")
        self.refresh()

        st = self.engine.state
        if st.table_cpu is not None and st.table_player is None:
            suit = st.table_cpu.palo
            has_suit = any(c.palo == suit for c in st.player_hand)
            if has_suit:
                self.info.set(f"CPU salió con {card}. Debes responder con palo {suit}.")
                self.busy = False
                self.refresh()
                return
            if st.deck:
                self.info.set(f"CPU salió con {card}. No tienes palo {suit}: roba carta a carta.")
            else:
                self.info.set(f"CPU salió con {card}. No hay mazo y no tienes palo {suit}: pulsa jugar para tomar la carta.")
            self.busy = False
            self.refresh()
            return

        self.busy = False

    def _cpu_respond_phase(self) -> None:
        st = self.engine.state
        if st.table_player is None or st.table_cpu is not None:
            self.busy = False
            return

        index: Optional[int] = None
        if self.mode == "ia" and self.bridge is not None and self.engine.cpu_legal_moves():
            index = self._ai_choice_or_wait("responder", self._cpu_respond_phase)
            if index is None:
                return
        _, cpu_card, responded = self.engine.respond_by_cpu(index)
        if responded and cpu_card:
            self.info.set(f"CPU responde con {cpu_card}.")
        else:
            self.info.set("CPU no pudo responder y toma tu carta.")
        self.refresh()
        self._queue_phase(600, self._resolve_phase)

    def _resolve_phase(self) -> None:
        st = self.engine.state
        if st.table_player is None and st.table_cpu is None:
            self.busy = False
            return

        summary = self.engine.resolve_trick()
        self._last_discard_card = summary.cpu_card if summary.responder == "CPU" else summary.player_card
        if self._last_discard_card is None:
            self._last_discard_card = summary.player_card or summary.cpu_card
        self.info.set(summary.note)
        self.refresh()
        self._queue_phase(900, self._clear_for_next_trick)

    def _clear_for_next_trick(self) -> None:
        ended = self.engine.check_match_end()
        if ended:
            self._cancel_phase_jobs()
            messagebox.showinfo("Partida terminada", f"Resultado: {ended}")
            self.busy = False
            self.refresh()
            return

        self.engine.clear_table()
        self.selected_index = None
        self.refresh()

        if not self.engine.state.turn_player:
            self.busy = True
            self._queue_phase(400, self._cpu_lead_phase)
            return

        self.busy = False
        self.info.set("Tu mano: elige una carta para salir.")
        self.refresh()

    def play_selected(self) -> None:
        if self.busy:
            return

        ended = self.engine.check_match_end()
        if ended:
            self._cancel_phase_jobs()
            messagebox.showinfo("Partida terminada", f"Resultado: {ended}")
            self.refresh()
            return

        st = self.engine.state

        try:
            if st.table_player is None and st.table_cpu is None:
                if st.turn_player:
                    if self.selected_index is None:
                        raise ValueError("Selecciona una carta para salir.")
                    played = self.engine.lead_by_player(self.selected_index)
                    self.selected_index = None
                    self.info.set(f"Sales con {played}.")
                    self.refresh()
                    self.busy = True
                    self._queue_phase(450, self._cpu_respond_phase)
                    return

                self.busy = True
                self._cpu_lead_phase()
                return

            if st.table_cpu is not None and st.table_player is None:
                suit = st.table_cpu.palo
                has_suit = any(c.palo == suit for c in st.player_hand)

                if has_suit:
                    if self.selected_index is None:
                        raise ValueError(f"Debes seleccionar una carta de palo {suit}.")
                    _, player_card, _ = self.engine.respond_by_player(self.selected_index)
                    self.selected_index = None
                    self.info.set(f"Respondes con {player_card}.")
                else:
                    if st.deck:
                        raise ValueError(f"No tienes palo {suit}. Debes robar carta.")
                    self.engine.player_cannot_respond_take_lead()
                    self.info.set("No pudiste responder y tomas la carta de la CPU.")

                self.refresh()
                self.busy = True
                self._queue_phase(500, self._resolve_phase)
                return

            if st.table_player is not None and st.table_cpu is None:
                self.busy = True
                self._cpu_respond_phase()
                return

        except ValueError as exc:
            self.info.set(f"Jugada inválida: {exc}")
            self._append_history_entry(f"Error: {exc}")
            self.busy = False

        self.refresh()

    def run(self) -> None:
        self.root.mainloop()


def run_gui(mode: CpuMode = "normal", mcp_port: int | None = None) -> None:
    QuinquisGUI(mode=mode, mcp_port=mcp_port).run()
