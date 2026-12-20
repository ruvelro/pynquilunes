from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PALOS_EB = ("Espadas", "Bastos")
PALOS_CO = ("Copas", "Oros")

ORDEN_EB = ["As", "2", "3", "4", "5", "6", "7", "Sota", "Caballo", "Rey"]
ORDEN_CO = ["Rey", "Caballo", "Sota", "7", "6", "5", "4", "3", "2", "As"]

# `facil` se mantiene por compatibilidad retroactiva y se trata como modo defensivo.
# `ia` delega las decisiones de la CPU en una IA externa conectada por MCP
# (ver `quinquis/ai_bridge.py` y `quinquis/mcp_server.py`).
CpuMode = Literal["facil", "normal", "agresivo", "defensivo", "abuelo", "ia"]
Winner = Literal["Jugador", "CPU", "Empate"]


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
