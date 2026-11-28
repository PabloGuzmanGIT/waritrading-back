"""Historial de cambios: registra quién hizo qué y cuándo.

Uso: `log_action(db, actor, "invitation.create", "invitation", inv.id, {...})`
antes del `db.commit()` del cambio, para que ambos queden en la misma transacción.
"""
from typing import Any, Optional

from sqlalchemy.orm import Session

from app import models
from app.timeutil import utcnow


def log_action(
    db: Session,
    actor_email: Optional[str],
    action: str,
    entity: str,
    entity_id: Any = None,
    detail: Optional[dict] = None,
) -> None:
    db.add(models.AuditLog(
        at=utcnow(),
        actor_email=actor_email,
        action=action,
        entity=entity,
        entity_id=None if entity_id is None else str(entity_id),
        detail=detail,
    ))
