from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .engine import GameEngine
from .models import CpuMode


class QuinquisSimpleGUI:
    def __init__(self, mode: CpuMode = "normal") -> None:
        self.engine = GameEngine()
        self.mode: CpuMode = mode
        self.engine.new_match(mode=self.mode, player_starts=True)

        self.root = tk.Tk()
        self.root.title("Quinquis - GUI Simple")
        self.root.geometry("900x620")

        self.status = tk.StringVar()
        self.table = tk.StringVar()
        self.info = tk.StringVar(value="Listo.")
        self.mode_var = tk.StringVar(value=self.mode)

        top = tk.Frame(self.root)
        top.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(top, text="Modo CPU:").pack(side="left")
        self.mode_box = ttk.Combobox(
            top,
            textvariable=self.mode_var,
            values=("normal", "agresivo", "defensivo", "abuelo", "facil"),
            state="readonly",
            width=11,
        )
        self.mode_box.pack(side="left", padx=(6, 8))

        tk.Button(top, text="Nueva partida (modo seleccionado)", command=self.new_match).pack(side="left")
        tk.Button(top, text="Jugar carta seleccionada", command=self.play_selected).pack(side="left", padx=8)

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

        tk.Label(body, text="Tu mano").grid(row=0, column=0, sticky="w", pady=(0, 4))
        tk.Label(body, text="Historial completo").grid(row=0, column=1, sticky="w", pady=(0, 4), padx=(10, 0))

        self.hand_list = tk.Listbox(body, height=14)
        self.hand_list.grid(row=1, column=0, sticky="nsew")

        history_frame = tk.Frame(body)
        history_frame.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        history_frame.rowconfigure(0, weight=1)
        history_frame.columnconfigure(0, weight=1)

        self.history_text = tk.Text(history_frame, wrap="word", state="disabled")
        self.history_text.grid(row=0, column=0, sticky="nsew")

        history_scroll = tk.Scrollbar(history_frame, command=self.history_text.yview)
        history_scroll.grid(row=0, column=1, sticky="ns")
        self.history_text.configure(yscrollcommand=history_scroll.set)

        tk.Label(self.root, textvariable=self.info, anchor="w", justify="left").pack(
            fill="x", padx=10, pady=(0, 10)
        )

        self.refresh()

    def refresh(self) -> None:
        st = self.engine.state
        self.status.set(
            f"Modo {self.mode.upper()} | Tu mano: {len(st.player_hand)} | CPU: {len(st.cpu_hand)} | "
            f"Mazo: {len(st.deck)} | V/D/E: {st.victories}/{st.defeats}/{st.draws}"
        )
        self.table.set(
            f"Mesa -> Jugador: {st.table_player if st.table_player else '(Ninguna)'} | "
            f"CPU: {st.table_cpu if st.table_cpu else '(Ninguna)'}"
        )

        self.hand_list.delete(0, tk.END)
        for idx, card in enumerate(st.player_hand):
            self.hand_list.insert(tk.END, f"{idx}: {card}")

        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", tk.END)
        if st.history:
            self.history_text.insert(tk.END, "\n".join(st.history))
        else:
            self.history_text.insert(tk.END, "(Vacío)")
        self.history_text.see(tk.END)
        self.history_text.configure(state="disabled")

        self.info.set(st.history[-1] if st.history else "Listo.")

    def new_match(self) -> None:
        self.mode = self.mode_var.get()  # type: ignore[assignment]
        self.engine.new_match(mode=self.mode, player_starts=True)
        self.refresh()

    def _cpu_if_leads(self) -> None:
        st = self.engine.state
        if st.table_player is None and st.table_cpu is None and not st.turn_player:
            card = self.engine.lead_by_cpu()
            self.info.set(f"La CPU sale con {card}.")

    def play_selected(self) -> None:
        st = self.engine.state

        if st.table_player is None and st.table_cpu is None:
            ended = self.engine.check_match_end()
            if ended:
                messagebox.showinfo("Partida terminada", f"Resultado: {ended}")
                self.refresh()
                return

        self._cpu_if_leads()
        st = self.engine.state

        try:
            if st.table_player is None and st.table_cpu is None and st.turn_player:
                if not self.hand_list.curselection():
                    raise ValueError("Selecciona una carta para salir.")
                idx = self.hand_list.curselection()[0]
                played = self.engine.lead_by_player(idx)
                self.info.set(f"Sales con {played}.")

            st = self.engine.state
            if st.table_player is not None and st.table_cpu is None:
                _, cpu_card, responded = self.engine.respond_by_cpu()
                if responded and cpu_card:
                    self.info.set(f"La CPU responde con {cpu_card}.")
                else:
                    self.info.set("La CPU no pudo responder y toma tu carta.")

            st = self.engine.state
            if st.table_cpu is not None and st.table_player is None:
                suit = st.table_cpu.palo
                has_suit = any(c.palo == suit for c in st.player_hand)
                if has_suit:
                    if not self.hand_list.curselection():
                        raise ValueError(f"Debes seleccionar una carta de palo {suit}.")
                    idx = self.hand_list.curselection()[0]
                    _, player_card, _ = self.engine.respond_by_player(idx)
                    self.info.set(f"Respondes con {player_card}.")
                else:
                    _, player_card, responded = self.engine.respond_by_player()
                    if responded and player_card:
                        self.info.set(f"Robas y respondes con {player_card}.")
                    else:
                        self.info.set("No pudiste responder y tomas la carta de la CPU.")

            summary = self.engine.resolve_trick()
            self.info.set(summary.note)
            self.engine.clear_table()

            ended = self.engine.check_match_end()
            if ended:
                messagebox.showinfo("Partida terminada", f"Resultado: {ended}")
        except ValueError as exc:
            messagebox.showwarning("Movimiento inválido", str(exc))

        self.refresh()

    def run(self) -> None:
        self.root.mainloop()


def run_simple_gui(mode: CpuMode = "normal") -> None:
    QuinquisSimpleGUI(mode=mode).run()
