"""Arranque del servidor en producción (Railway): escucha en IPv4 e IPv6 a la vez.

Por qué existe: en Railway el backend recibe tráfico por dos vías.
- Dominio público (*.up.railway.app): entra por IPv4.
- Red privada (*.railway.internal): en este entorno es solo IPv6.

`uvicorn --host 0.0.0.0` escucha solo IPv4 (la red privada falla) y
`uvicorn --host ::` deja el socket como solo IPv6 (asyncio activa IPV6_V6ONLY),
así que se cae el dominio público. Aquí se crea un único socket dual-stack
(IPV6_V6ONLY=0) que acepta las dos y se le entrega a uvicorn.

En local se puede seguir usando `uvicorn main:app --reload` (ver iniciar.sh).
"""
import logging
import os
import socket

import uvicorn

logger = logging.getLogger("uvicorn.error")


def make_socket(port: int) -> socket.socket:
    """Socket dual-stack en [::]:port; si no hay IPv6, cae a 0.0.0.0:port."""
    if socket.has_ipv6:
        try:
            sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            sock.bind(("::", port))
            sock.listen(2048)
            sock.set_inheritable(True)
            return sock
        except OSError as exc:
            logger.warning("No se pudo abrir el socket dual-stack (%s); se usa solo IPv4.", exc)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    sock.listen(2048)
    sock.set_inheritable(True)
    return sock


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    sock = make_socket(port)
    family = "IPv4 + IPv6" if sock.family == socket.AF_INET6 else "solo IPv4"
    print(f"Wari API escuchando en el puerto {port} ({family})", flush=True)
    config = uvicorn.Config("main:app", log_level=os.environ.get("LOG_LEVEL", "info"))
    uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
