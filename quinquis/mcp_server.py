"""Servidor MCP para que una IA externa controle a la CPU ("la máquina").

Se arranca desde el propio juego en un hilo aparte (modo de CPU `ia`) y escucha en
HTTP local (Streamable HTTP), por defecto en http://127.0.0.1:8765/mcp. Cualquier
cliente MCP (Claude Code, Claude Desktop, etc.) puede conectarse y jugar.

Requiere el SDK oficial: `python -m pip install "mcp>=2"`.
"""

from __future__ import annotations

import threading
from typing import Any

from .ai_bridge import CpuBridge

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MCP_PATH = "/mcp"

RULES = """\
QUINQUIS - baraja española de 40 cartas (Espadas, Bastos, Copas, Oros).
Tú eres la máquina (la CPU) y juegas contra un humano.

Objetivo: quedarte sin cartas antes que el rival. Cada uno empieza con 4.

Cada baza:
1. Sale quien tiene el turno (puede jugar cualquier carta).
2. El otro responde: si tiene el palo de salida DEBE jugar ese palo. Si no lo
   tiene, roba del mazo hasta encontrarlo (automático) y lo juega; si el mazo se
   acaba sin encontrarlo, se lleva la carta que salió a su mano.
3. Mismo palo: gana la carta más fuerte y quien gana sale en la siguiente baza.
   Palos distintos o sin respuesta: conserva la salida quien abrió.

Fuerza (campo `fuerza`, mayor gana dentro del mismo palo):
- Espadas/Bastos: As < 2 < 3 < 4 < 5 < 6 < 7 < Sota < Caballo < Rey
- Copas/Oros:     Rey < Caballo < Sota < 7 < 6 < 5 < 4 < 3 < 2 < As

Pistas: salir con un palo que el rival no tiene le obliga a robar (malo para él);
ganar la baza te da la salida.
"""

INSTRUCTIONS = f"""\
Controlas a la máquina (CPU) en una partida de Quinquis contra un humano.
Bucle de juego: llama a `esperar_turno`; cuando devuelva `tu_turno: true`, elige
una carta de `jugadas_legales` y llama a `jugar_carta` con su índice o nombre.
Repite. Si devuelve `resultado`, la partida terminó: sigue esperando la próxima.
No ves las cartas del humano: decide solo con lo que muestra el estado.

{RULES}"""


def build_server(bridge: CpuBridge) -> Any:
    import anyio
    from mcp.server.mcpserver import MCPServer

    server = MCPServer(
        name="quinquis-maquina",
        title="Quinquis: controla a la máquina",
        instructions=INSTRUCTIONS,
        log_level="WARNING",
    )

    @server.tool(title="Estado de la partida")
    def estado() -> dict[str, Any]:
        """Estado actual visto por la máquina: tu mano, la mesa, cartas del rival y del
        mazo, jugadas legales, marcador e historial. No bloquea."""
        return bridge.snapshot()

    @server.tool(title="Esperar mi turno")
    async def esperar_turno(timeout_segundos: int = 60) -> dict[str, Any]:
        """Espera hasta que la máquina tenga que jugar (o termine la partida) y devuelve
        el estado. `timeout_segundos` entre 1 y 300; si vence, devuelve el estado con
        `tu_turno: false` y basta con volver a llamar."""
        timeout = float(min(max(timeout_segundos, 1), 300))
        return await anyio.to_thread.run_sync(bridge.wait_turn, timeout)

    @server.tool(title="Jugar carta")
    def jugar_carta(carta: str) -> dict[str, Any]:
        """Juega una carta de la mano de la máquina. `carta` es el índice (p. ej. "2")
        o el nombre exacto (p. ej. "Sota-Oros"). Solo vale si es tu turno y la carta
        está en `jugadas_legales`."""
        return bridge.submit(carta)

    @server.tool(title="Reglas")
    def reglas() -> str:
        """Reglas de Quinquis y orden de fuerza de las cartas."""
        return RULES

    return server


class McpServerThread:
    """Ejecuta el servidor MCP (uvicorn) en un hilo daemon."""

    def __init__(self, bridge: CpuBridge, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.bridge = bridge
        self.host = host
        self.port = port
        self._uvicorn_server: Any = None
        self._thread: threading.Thread | None = None
        self.error: BaseException | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}{MCP_PATH}"

    def start(self, wait_seconds: float = 5.0) -> None:
        import uvicorn

        server = build_server(self.bridge)
        app = server.streamable_http_app(streamable_http_path=MCP_PATH, host=self.host)
        config = uvicorn.Config(app, host=self.host, port=self.port, log_level="warning")
        self._uvicorn_server = uvicorn.Server(config)

        def _run() -> None:
            try:
                self._uvicorn_server.run()
            except BaseException as exc:  # pragma: no cover - se informa al llamar
                self.error = exc

        self._thread = threading.Thread(target=_run, name="quinquis-mcp", daemon=True)
        self._thread.start()

        # Esperar a que uvicorn esté escuchando (o falle, p. ej. puerto ocupado).
        waited = 0.0
        while waited < wait_seconds:
            if self._uvicorn_server.started:
                return
            if not self._thread.is_alive():
                break
            self._thread.join(0.05)
            waited += 0.05
        if self.error is None or isinstance(self.error, SystemExit):
            reason = f"¿el puerto {self.port} está ocupado? Prueba otro con --mcp-port"
        else:
            reason = str(self.error)
        raise RuntimeError(f"No se pudo arrancar el servidor MCP en {self.url} ({reason}).")

    def stop(self) -> None:
        if self._uvicorn_server is not None:
            self._uvicorn_server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=3)


def start_ai_control(port: int | None = None, host: str = DEFAULT_HOST) -> tuple[CpuBridge, McpServerThread]:
    """Crea el puente y arranca el servidor MCP. Lanza RuntimeError con un mensaje claro."""
    try:
        import mcp.server.mcpserver  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "Falta el SDK de MCP para el modo IA. Instálalo con:\n"
            '    python -m pip install "mcp>=2"'
        ) from exc
    bridge = CpuBridge()
    server = McpServerThread(bridge, host=host, port=port or DEFAULT_PORT)
    server.start()
    return bridge, server
