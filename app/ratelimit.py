"""Rate limiting compartido (login, registro, invitaciones, formulario).

Almacenamiento en memoria: suficiente para una sola instancia; con varias
réplicas usar Redis vía `storage_uri`.
"""
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def _client_ip(request: Request) -> str:
    """IP real del cliente. Detrás del proxy de Railway el socket es el del
    proxy, así que tomamos la primera entrada de X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return get_remote_address(request)


limiter = Limiter(key_func=_client_ip)
