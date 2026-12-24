from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PALOS_EB = ("Espadas", "Bastos")
PALOS_CO = ("Copas", "Oros")

ORDEN_EB = ["As", "2", "3", "4", "5", "6", "7", "Sota", "Caballo", "Rey"]
ORDEN_CO = ["Rey", "Caballo", "Sota", "7", "6", "5", "4", "3", "2", "As"]

# `facil` es un alias histórico de `defensivo`: el motor lo normaliza al empezar la partida.
# `ia` delega las decisiones de la CPU en una IA externa conectada por MCP
# (ver `quinquis/ai_bridge.py` y `quinquis/mcp_server.py`).
CpuMode = Literal["facil", "normal", "agresivo", "defensivo", "abuelo", "ia"]
Winner = Literal["Jugador", "CPU", "Empate"]

# Modos reales, de más fácil a más difícil, con su descripción para las interfaces.
CPU_MODES: dict[str, str] = {
    "defensivo": "Sale con su carta más floja y gana cada baza con lo justo. No cuenta cartas.",
    "normal": "Sale con su carta más fuerte y, cuando se acaba el mazo, calcula el final de la partida.",
    "agresivo": "Cuenta las cartas que han salido para salir por donde más daño hace y pelea cada baza.",
    "abuelo": "Te ve la mano y cuenta las cartas del mazo: busca dejarte sin palo.",
    "ia": "Otra IA (Claude u otra conectada por MCP) decide las jugadas de la CPU. No ve tu mano.",
}

# Modo en el que una IA externa controla a la CPU, y modos que decide el propio motor.
AI_MODE: CpuMode = "ia"
LOCAL_CPU_MODES: tuple[str, ...] = tuple(m for m in CPU_MODES if m != AI_MODE)


def normalize_mode(mode: str) -> CpuMode:
    if mode == "facil":
        return "defensivo"
    if mode not in CPU_MODES:
        raise ValueError(f"Modo de CPU desconocido: {mode}")
    return mode  # type: ignore[return-value]


@dataclass(frozen=True)
class Card:
    valor: str
    palo: str

    def __str__(self) -> str:
        return f"{self.valor}-{self.palo}"

    def strength(self) -> int:
        if self.palo in PALOS_EB:
            return ORDEN_EB.index(self.valor)
        return ORDEN_CO.index(self.valor)
