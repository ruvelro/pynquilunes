from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Callable, Optional

from .ai_bridge import CpuBridge, RequestKind, cpu_view
from .engine import GameEngine
from .models import AI_MODE, CPU_MODES, CpuMode, normalize_mode

if TYPE_CHECKING:
    from .mcp_server import McpServerThread


class QuinquisSimpleGUI:
    """Ventana sencilla, sin imágenes: lista de cartas, botones e historial."""

    def __init__(self, mode: CpuMode = "normal", mcp_port: Optional[int] = None) -> None:
        self.engine = GameEngine()
        self.mode: CpuMode = normalize_mode(mode)
        self.mcp_port = mcp_port
        self.bridge: Optional[CpuBridge] = None
        self.mcp_server: Optional[McpServerThread] = None
        # True mientras se espera la jugada de la IA externa (modo `ia`).
        self.waiting_ai = False
        self._ai_job: Optional[str] = None

        self.root = tk.Tk()
        self.root.title("Quinquis - GUI sencilla")
        self.root.geometry("900x620")

        self.status = tk.StringVar()
        self.table = tk.StringVar()
        self.info = tk.StringVar()
        self.mode_var = tk.StringVar(value=self.mode)

        top = tk.Frame(self.root)
        top.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(top, text="Modo CPU:").pack(side="left")
        self.mode_box = ttk.Combobox(
            top, textvariable=self.mode_var, values=list(CPU_MODES), state="readonly", width=11
        )
        self.mode_box.pack(side="left", padx=(6, 8))

        tk.Button(top, text="Nueva partida", command=self.new_match).pack(side="left")
        self.play_btn = tk.Button(top, text="Jugar carta", command=self.play_selected)
        self.play_btn.pack(side="left", padx=8)
        self.draw_btn = tk.Button(top, text="Robar carta", command=self.draw_card)
        self.draw_btn.pack(side="left")
        tk.Button(top, text="Sugerencia", command=self.suggest).pack(side="left", padx=8)

        tk.Label(self.root, textvariable=self.status, anchor="w", justify="left").pack(
            fill="x", padx=10, pady=(0, 4)
        )
        tk.Label(self.root, textvariable=self.table, anchor="w", justify="left").pack(
            fill="x", padx=10, pady=(0, 8)
        )

        body = tk.Frame(self.root)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(1, weight=1)

        tk.Label(body, text="Tu mano (doble clic para jugar)").grid(row=0, column=0, sticky="w", pady=(0, 4))
        tk.Label(body, text="Historial").grid(row=0, column=1, sticky="w", pady=(0, 4), padx=(10, 0))

        self.hand_list = tk.Listbox(body, height=14, exportselection=False)
        self.hand_list.grid(row=1, column=0, sticky="nsew")
        self.hand_list.bind("<Double-Button-1>", lambda _e: self.play_selected())

        history_frame = tk.Frame(body)
        history_frame.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        history_frame.rowconfigure(0, weight=1)
        history_frame.columnconfigure(0, weight=1)

        self.history_text = tk.Text(history_frame, wrap="word", state="disabled")
        self.history_text.grid(row=0, column=0, sticky="nsew")

        history_scroll = tk.Scrollbar(history_frame, command=self.history_text.yview)
        history_scroll.grid(row=0, column=1, sticky="ns")
        self.history_text.configure(yscrollcommand=history_scroll.set)

        tk.Label(self.root, textvariable=self.info, anchor="w", justify="left", fg="#1e3a8a").pack(
            fill="x", padx=10, pady=(0, 10)
        )

        if self.mode == AI_MODE and not self._ensure_ai_server():
            self.mode = "normal"
            self.mode_var.set(self.mode)
        self.engine.new_match(mode=self.mode)
        self._advance()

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

    def _cancel_ai_wait(self) -> None:
        if self._ai_job is not None:
            self.root.after_cancel(self._ai_job)
            self._ai_job = None
        self.waiting_ai = False

    def _ask_ai(self, kind: RequestKind, then: Callable[[Optional[int]], None]) -> None:
        """Llama a `then(índice)` con la carta que elija la IA; con None si la CPU juega sola
        (otro modo, no hay nada que elegir o la IA no contesta a tiempo)."""
        bridge = self.bridge
        if self.mode != AI_MODE or bridge is None or not self.engine.cpu_legal_moves():
            then(None)
            return
        bridge.request(kind, cpu_view(self.engine))
        self.waiting_ai = True
        self.refresh()

        def poll() -> None:
            self._ai_job = None
            choice = bridge.poll_choice()
            remaining = bridge.seconds_until_fallback()
            if choice is None and remaining is not None and remaining > 0:
                url = self.mcp_server.url if self.mcp_server is not None else ""
                seconds = int(remaining) + 1
                if bridge.ai_connected:
                    self.info.set(f"La IA está pensando… (la CPU jugará sola en {seconds} s)")
                else:
                    self.info.set(f"Ninguna IA conectada a {url}. La CPU jugará sola en {seconds} s.")
                self._ai_job = self.root.after(200, poll)
                return
            if choice is None:
                bridge.cancel_request()
            self.waiting_ai = False
            then(choice)

        poll()

    # ---------------------------------------------------------------- pantalla

    def refresh(self) -> None:
        st = self.engine.state
        if self.bridge is not None:
            self.bridge.publish(cpu_view(self.engine))
        self.status.set(
            f"Modo {self.mode.upper()} | Tu mano: {len(st.player_hand)} | CPU: {len(st.cpu_hand)} | "
            f"Mazo: {len(st.deck)} | V/D/E: {st.victories}/{st.defeats}/{st.draws}"
        )
        self.table.set(
            f"Mesa -> Jugador: {st.table_player if st.table_player else '(Ninguna)'} | "
            f"CPU: {st.table_cpu if st.table_cpu else '(Ninguna)'}"
        )

        selected = self.hand_list.curselection()
        self.hand_list.delete(0, tk.END)
        for card in st.player_hand:
            self.hand_list.insert(tk.END, str(card))
        if selected and selected[0] < len(st.player_hand):
            self.hand_list.selection_set(selected[0])

        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", tk.END)
        self.history_text.insert(tk.END, "\n".join(st.history) if st.history else "(Vacío)")
        self.history_text.see(tk.END)
        self.history_text.configure(state="disabled")

        ended = st.match_result is not None
        must_draw = self.engine.player_can_draw_for_response()
        self.draw_btn.configure(state="normal" if must_draw and not self.waiting_ai else "disabled")
        self.play_btn.configure(
            state="disabled" if ended or must_draw or self.waiting_ai else "normal",
            text="Tomar carta" if self.engine.player_must_take_lead() else "Jugar carta",
        )

    def _select(self, index: int | None) -> None:
        self.hand_list.selection_clear(0, tk.END)
        if index is not None:
            self.hand_list.selection_set(index)
            self.hand_list.see(index)

    # ------------------------------------------------------------------ flujo

    def _advance(self, prefix: str = "") -> None:
        """Deja la partida esperando al jugador: comprueba el final y hace salir a la CPU si le toca."""
        engine = self.engine
        st = engine.state

        ended = engine.check_match_end()
        if ended:
            self.info.set(f"{prefix} Partida terminada: {ended}.".strip())
            self.refresh()
            messagebox.showinfo("Partida terminada", f"Resultado: {ended}")
            return

        if st.turn_player:
            self.info.set(f"{prefix} Te toca salir: elige una carta.".strip())
            self._select(None)
            self.refresh()
            return

        def cpu_leads(index: Optional[int]) -> None:
            card = engine.lead_by_cpu(index)
            suit = card.palo
            message = f"{prefix} La CPU sale con {card}.".strip()
            if engine.player_can_draw_for_response():
                message += f" No tienes {suit}: roba carta."
            elif engine.player_must_take_lead():
                message += f" No tienes {suit} y no queda mazo: pulsa «Tomar carta»."
            else:
                message += f" Responde con {suit}."
            self.info.set(message)
            self._select(None)
            self.refresh()

        self._ask_ai("salir", cpu_leads)

    def _finish_trick(self, prefix: str) -> None:
        summary = self.engine.resolve_trick()
        self.engine.clear_table()
        self._advance(f"{prefix} {summary.note}")

    def new_match(self) -> None:
        st = self.engine.state
        if len(st.history) > 1 and st.match_result is None:
            if not messagebox.askyesno("Nueva partida", "Hay una partida en curso. ¿Empezar otra?"):
                return
        mode = normalize_mode(self.mode_var.get())
        if mode == AI_MODE and not self._ensure_ai_server():
            self.mode_var.set(self.mode)
            return
        self._cancel_ai_wait()
        self.mode = mode
        if self.bridge is not None:
            self.bridge.new_match()
        self.engine.new_match(mode=self.mode)
        self._advance()

    def suggest(self) -> None:
        idx = None if self.waiting_ai else self.engine.suggest_player_move()
        if idx is None:
            self.info.set("Ahora no toca jugar carta.")
            return
        self._select(idx)
        self.info.set(f"Sugerencia: {self.engine.state.player_hand[idx]}.")

    def draw_card(self) -> None:
        engine = self.engine
        if self.waiting_ai:
            return
        try:
            card = engine.draw_one_for_player_response()
        except ValueError as exc:
            self.info.set(str(exc))
            return
        suit = engine.state.table_cpu.palo if engine.state.table_cpu else ""
        if card.palo == suit:
            self.info.set(f"Robas {card}. Ya puedes responder.")
            self.refresh()
            self._select(len(engine.state.player_hand) - 1)
        elif engine.player_must_take_lead():
            self.info.set(f"Robas {card}. Mazo agotado sin {suit}: pulsa «Tomar carta».")
            self.refresh()
        else:
            self.info.set(f"Robas {card}. Sigue robando hasta encontrar {suit}.")
            self.refresh()

    def play_selected(self) -> None:
        engine = self.engine
        if self.waiting_ai:
            return
        if engine.state.match_result is not None:
            self.info.set("La partida ha terminado: pulsa «Nueva partida».")
            return
        if engine.player_can_draw_for_response():
            self.info.set("No tienes el palo de salida: roba carta.")
            return

        selection = self.hand_list.curselection()
        try:
            if engine.player_must_take_lead():
                card = engine.player_cannot_respond_take_lead()
                self._finish_trick(f"Te llevas {card}.")
            elif engine.player_response_pending():
                if not selection:
                    raise ValueError("Selecciona una carta para responder.")
                card = engine.respond_by_player(selection[0])
                self._finish_trick(f"Respondes con {card}.")
            else:
                if not selection:
                    raise ValueError("Selecciona una carta para salir.")
                card = engine.lead_by_player(selection[0])

                def cpu_responds(index: Optional[int]) -> None:
                    drawn, cpu_card, responded = engine.respond_by_cpu(index)
                    robo = f" tras robar {len(drawn)}" if drawn else ""
                    if responded:
                        self._finish_trick(f"Sales con {card}; la CPU responde con {cpu_card}{robo}.")
                    else:
                        self._finish_trick(f"Sales con {card}; la CPU no puede responder{robo} y se la lleva.")

                self._ask_ai("responder", cpu_responds)
        except ValueError as exc:
            self.info.set(str(exc))
            self.refresh()

    def run(self) -> None:
        self.root.mainloop()


def run_simple_gui(mode: CpuMode = "normal", mcp_port: Optional[int] = None) -> None:
    QuinquisSimpleGUI(mode=mode, mcp_port=mcp_port).run()
