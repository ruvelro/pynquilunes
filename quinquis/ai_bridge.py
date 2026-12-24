"""Puente entre el juego y una IA externa que controla a la CPU ("la máquina").

El juego (hilo de la GUI o de la consola) y el servidor MCP (otro hilo) solo se
comunican a través de `CpuBridge`, que es seguro entre hilos:

- El juego publica lo que la máquina puede ver (`publish`) y, cuando le toca
  decidir, abre una petición (`request`). Después recoge la decisión con
  `poll_choice` (sin bloquear, para Tk) o `wait_choice` (bloqueando, consola).
  Si la IA no contesta a tiempo (`seconds_until_fallback`), retira la petición
  con `cancel_request` y la CPU juega sola.
- La IA consulta el estado (`snapshot`), espera su turno (`wait_turn`) y juega
  una carta (`submit`).

La vista de la máquina NUNCA incluye las cartas del jugador ni el orden del mazo:
la IA juega con la misma información que tendría una persona.
"""

from __future__ import annotations

import copy
import threading
import time
from typing import Any, Literal, Optional

from .engine import GameEngine
from .models import Card

RequestKind = Literal["salir", "responder"]

HISTORY_LIMIT = 15

# Cuánto espera el juego a la IA antes de que la CPU juegue sola (como en modo Normal):
# poco si no hay ninguna IA conectada, bastante más si la hay y está pensando.
NO_AI_TIMEOUT = 60.0
THINKING_TIMEOUT = 180.0
# Una IA cuenta como conectada si está esperando turno o ha llamado hace menos de esto.
AI_SEEN_WINDOW = THINKING_TIMEOUT


def _card_info(index: int, card: Card) -> dict[str, Any]:
    return {
        "indice": index,
        "carta": str(card),
        "valor": card.valor,
        "palo": card.palo,
        "fuerza": card.strength(),
    }


def cpu_view(engine: GameEngine) -> dict[str, Any]:
    """Estado del juego visto desde la máquina (sin información oculta)."""
    st = engine.state
    if st.trick_leader_player is None:
        leader = None
    else:
        leader = "jugador" if st.trick_leader_player else "ia"

    result = st.match_result
    result_text = None
    if result == "CPU":
        result_text = "Gana la IA (se quedó sin cartas primero)."
    elif result == "Jugador":
        result_text = "Gana el jugador humano."
    elif result == "Empate":
        result_text = "Empate."

    return {
        "mano_ia": [_card_info(i, c) for i, c in enumerate(st.cpu_hand)],
        "mesa": {
            "carta_jugador": str(st.table_player) if st.table_player else None,
            "carta_ia": str(st.table_cpu) if st.table_cpu else None,
            "salio": leader,
        },
        "cartas_jugador": len(st.player_hand),
        "cartas_mazo": len(st.deck),
        "jugadas_legales": engine.cpu_legal_moves(),
        "marcador_ia": {
            "victorias": st.defeats,
            "derrotas": st.victories,
            "empates": st.draws,
        },
        "resultado": result_text,
        "historial": st.history[-HISTORY_LIMIT:],
    }


class CpuBridge:
    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._view: dict[str, Any] = {}
        self._pending: Optional[RequestKind] = None
        self._choice: Optional[int] = None
        self._turn_id = 0
        self._match_id = 0
        self._result_reported_for: Optional[int] = None
        # Último final de partida publicado, para avisar a la IA aunque ya haya empezado otra.
        self._final_view: Optional[dict[str, Any]] = None
        self._final_match: Optional[int] = None
        # Instantes de `time.monotonic()`.
        self._last_ai_activity: Optional[float] = None
        self._requested_at: Optional[float] = None
        self._waiters = 0

    # ------------------------------------------------------------------ juego
    def new_match(self) -> None:
        """Llamar al empezar una partida nueva: descarta peticiones viejas."""
        with self._cond:
            self._match_id += 1
            self._pending = None
            self._choice = None
            self._cond.notify_all()

    def publish(self, view: dict[str, Any]) -> None:
        with self._cond:
            self._view = view
            if view.get("resultado") and self._final_match != self._match_id:
                self._final_view = copy.deepcopy(view)
                self._final_match = self._match_id
            self._cond.notify_all()

    def request(self, kind: RequestKind, view: dict[str, Any]) -> None:
        """Pide a la IA que decida. `view` debe tener `jugadas_legales` no vacío."""
        if not view.get("jugadas_legales"):
            raise ValueError("No hay jugadas legales que pedir a la IA.")
        with self._cond:
            self._view = view
            self._turn_id += 1
            self._pending = kind
            self._choice = None
            self._requested_at = time.monotonic()
            self._cond.notify_all()

    def cancel_request(self) -> None:
        """Retira la petición en curso: la CPU va a jugar sin esperar más a la IA."""
        with self._cond:
            self._pending = None
            self._choice = None
            self._cond.notify_all()

    def _ai_connected_locked(self) -> bool:
        if self._waiters > 0:
            return True
        last = self._last_ai_activity
        return last is not None and time.monotonic() - last < AI_SEEN_WINDOW

    @property
    def ai_connected(self) -> bool:
        """True si hay una IA esperando turno o ha dado señales hace poco."""
        with self._cond:
            return self._ai_connected_locked()

    def seconds_until_fallback(self) -> Optional[float]:
        """Segundos que quedan para dejar de esperar a la IA. None si no se le ha pedido nada."""
        with self._cond:
            if self._pending is None or self._choice is not None or self._requested_at is None:
                return None
            limit = THINKING_TIMEOUT if self._ai_connected_locked() else NO_AI_TIMEOUT
            return max(0.0, self._requested_at + limit - time.monotonic())

    def poll_choice(self) -> Optional[int]:
        """Devuelve el índice elegido por la IA (y cierra la petición) o None."""
        with self._cond:
            if self._pending is None or self._choice is None:
                return None
            choice = self._choice
            self._pending = None
            self._choice = None
            self._cond.notify_all()
            return choice

    def wait_choice(self, timeout: Optional[float] = None) -> Optional[int]:
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while self._pending is not None and self._choice is None:
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    return None
                self._cond.wait(remaining)
        return self.poll_choice()

    @property
    def waiting_for_ai(self) -> bool:
        with self._cond:
            return self._pending is not None and self._choice is None

    # --------------------------------------------------------------------- IA
    def _snapshot_locked(self) -> dict[str, Any]:
        snap = copy.deepcopy(self._view)
        my_turn = self._pending is not None and self._choice is None
        snap["tu_turno"] = my_turn
        snap["accion"] = self._pending if my_turn else None
        snap["turno_id"] = self._turn_id
        if not my_turn:
            snap["jugadas_legales"] = []
        if my_turn:
            if self._pending == "salir":
                snap["instruccion"] = "Te toca SALIR: juega cualquier carta de tu mano con jugar_carta."
            else:
                palo = (snap.get("mesa") or {}).get("carta_jugador", "")
                snap["instruccion"] = (
                    f"Te toca RESPONDER a {palo}: juega una carta del mismo palo "
                    "(índices en jugadas_legales)."
                )
        elif snap.get("resultado"):
            snap["instruccion"] = "Partida terminada. Espera a que el humano empiece otra (esperar_turno)."
        elif self._pending is not None:
            snap["instruccion"] = "Jugada recibida; el juego la está aplicando."
        else:
            snap["instruccion"] = "Turno del jugador humano. Llama a esperar_turno."
        return snap

    def snapshot(self) -> dict[str, Any]:
        with self._cond:
            self._last_ai_activity = time.monotonic()
            return self._snapshot_locked()

    def wait_turn(self, timeout: float) -> dict[str, Any]:
        """Bloquea hasta que la IA deba jugar, termine la partida o venza el plazo."""
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            self._waiters += 1
            try:
                while True:
                    if self._final_match is not None and self._result_reported_for != self._final_match:
                        # Primero el final de la partida anterior, aunque ya se juegue otra.
                        self._result_reported_for = self._final_match
                        snap = copy.deepcopy(self._final_view or {})
                        snap.update(tu_turno=False, accion=None, jugadas_legales=[], turno_id=self._turn_id)
                        snap["instruccion"] = "Partida terminada. Llama a esperar_turno para la siguiente."
                        return snap
                    if self._pending is not None and self._choice is None:
                        break
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        snap = self._snapshot_locked()
                        snap["nota"] = "Sin novedades en el plazo; vuelve a llamar a esperar_turno."
                        return snap
                    self._cond.wait(remaining)
                return self._snapshot_locked()
            finally:
                self._waiters -= 1
                self._last_ai_activity = time.monotonic()

    def submit(self, carta: str | int) -> dict[str, Any]:
        """Registra la jugada de la IA. Acepta índice o nombre (p. ej. 'Sota-Oros')."""
        with self._cond:
            self._last_ai_activity = time.monotonic()
            if self._pending is None or self._choice is not None:
                raise ValueError("No es tu turno. Llama a esperar_turno antes de jugar.")
            hand: list[dict[str, Any]] = self._view.get("mano_ia", [])
            legal: list[int] = self._view.get("jugadas_legales", [])
            index = self._resolve_card(carta, hand)
            if index not in legal:
                legal_names = [hand[i]["carta"] for i in legal]
                raise ValueError(
                    f"Jugada ilegal: {hand[index]['carta']}. Opciones válidas: {', '.join(legal_names)}."
                )
            self._choice = index
            self._cond.notify_all()
            return {"ok": True, "jugada": hand[index]["carta"], "accion": self._pending}

    @staticmethod
    def _resolve_card(carta: str | int, hand: list[dict[str, Any]]) -> int:
        raw = str(carta).strip()
        if raw.lstrip("-").isdigit():
            index = int(raw)
            if not 0 <= index < len(hand):
                raise ValueError(f"Índice fuera de rango: {index}. Tienes {len(hand)} cartas (0-{len(hand) - 1}).")
            return index
        wanted = raw.lower().replace(" de ", "-").replace(" ", "-")
        for info in hand:
            if info["carta"].lower() == wanted:
                return int(info["indice"])
        names = ", ".join(info["carta"] for info in hand)
        raise ValueError(f"No tienes la carta '{raw}'. Tu mano: {names}.")
