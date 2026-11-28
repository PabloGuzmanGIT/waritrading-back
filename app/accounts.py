"""Cuentas del portal: registro libre, invitaciones, gestión de usuarios e historial.

Reglas (decididas con el negocio, 2026-11-27):
- Socios y compradores se registran solos y quedan ACTIVOS de inmediato; el admin
  recibe un aviso por correo y revisa después.
- Admin, colaborador y almacén solo entran por invitación de un admin. La
  invitación queda ligada al correo invitado (el mismo que luego usará con Google).
- Todo cambio de cuentas queda en el historial (audit_log).
"""
import datetime
import hashlib
import secrets
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import models, roles
from app.audit import log_action
from app.auth import check_role, create_access_token, get_current_user, user_to_dict
from app.database import get_db, settings
from app.notifications import build_invitation_email, build_new_account_alert, send_email
from app.ratelimit import limiter
from app.schemas import (
    AuditOut, InvitationAccept, InvitationCreate, InvitationInfo, InvitationOut,
    RegisterRequest, TokenResponse, UserAdminOut, UserAdminUpdate, UserProfile,
)
from app.security import hash_password
from app.timeutil import utcnow

router = APIRouter()

admin_only = check_role([roles.ADMIN])


# ------------------------------------------------------------------------------
# Utilidades
# ------------------------------------------------------------------------------

def session_response(user: models.User) -> dict:
    """Respuesta estándar de inicio de sesión (login, registro, invitación)."""
    return {
        "access_token": create_access_token(user.email, user.role),
        "token_type": "bearer",
        "user": user_to_dict(user),
    }


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _norm_email(email: str) -> str:
    return email.strip().lower()


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def _invitation_status(inv: models.Invitation, now: datetime.datetime) -> str:
    if inv.revoked_at:
        return "revocada"
    if inv.accepted_at:
        return "aceptada"
    if inv.expires_at <= now:
        return "vencida"
    return "pendiente"


def _invitation_out(inv: models.Invitation, now: datetime.datetime, **extra) -> dict:
    return {
        "id": inv.id,
        "email": inv.email,
        "role": inv.role,
        "invited_by": inv.invited_by,
        "created_at": inv.created_at,
        "expires_at": inv.expires_at,
        "status": _invitation_status(inv, now),
        **extra,
    }


def _invite_link(token: str, locale: str = "es") -> str:
    return f"{settings.PUBLIC_SITE_URL.rstrip('/')}/{locale}/portal/invite?token={token}"


def _require_privacy(accepted: bool) -> None:
    if not accepted:
        raise HTTPException(
            status_code=422,
            detail="Debes aceptar el tratamiento de datos personales (Ley 29733).",
        )


def _load_open_invitation(token: str, db: Session) -> models.Invitation:
    inv = db.query(models.Invitation).filter(
        models.Invitation.token_hash == _hash_token(token)
    ).first()
    if inv is None:
        raise HTTPException(status_code=404, detail="Invitación no encontrada.")
    status = _invitation_status(inv, utcnow())
    if status != "pendiente":
        raise HTTPException(status_code=410, detail=f"Esta invitación ya no es válida ({status}).")
    return inv


# ------------------------------------------------------------------------------
# Registro libre (socios y compradores)
# ------------------------------------------------------------------------------

@router.post("/api/auth/register", response_model=TokenResponse)
@limiter.limit("5/minute; 20/hour")
def register(
    request: Request,
    data: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    _require_privacy(data.accept_privacy)
    if data.role == roles.COMPRADOR and not data.buyer_type:
        raise HTTPException(status_code=422, detail="Indica el tipo de comprador.")

    email = _norm_email(data.email)
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con este correo. Inicia sesión.")

    now = utcnow()
    name = data.name.strip()
    user = models.User(
        email=email,
        name=name,
        name_en=name,
        role=data.role,
        buyer_type=data.buyer_type if data.role == roles.COMPRADOR else None,
        status=roles.STATUS_ACTIVE,
        company=_clean(data.company),
        phone=_clean(data.phone),
        country=_clean(data.country),
        auth_provider="password",
        password_hash=hash_password(data.password),
        privacy_accepted_at=now,
        privacy_version=roles.PRIVACY_VERSION,
        created_at=now,
    )
    db.add(user)
    log_action(db, email, "user.register", "user", email,
               {"role": user.role, "buyer_type": user.buyer_type})
    db.commit()

    background_tasks.add_task(send_email, build_new_account_alert(user), "nuevo registro")
    return session_response(user)


@router.get("/api/auth/me", response_model=UserProfile)
def me(current_user: dict = Depends(get_current_user)):
    return current_user


# ------------------------------------------------------------------------------
# Invitaciones (usuarios internos)
# ------------------------------------------------------------------------------

@router.post("/api/admin/invitations", response_model=InvitationOut)
def create_invitation(
    data: InvitationCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: dict = Depends(admin_only),
):
    email = _norm_email(data.email)
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(status_code=409, detail="Ese correo ya tiene una cuenta. Cambia su rol desde la lista de usuarios.")

    now = utcnow()
    # Una invitación vigente por correo: las anteriores pendientes se revocan.
    for old in db.query(models.Invitation).filter(
        models.Invitation.email == email,
        models.Invitation.accepted_at.is_(None),
        models.Invitation.revoked_at.is_(None),
    ):
        old.revoked_at = now

    token = secrets.token_urlsafe(32)
    inv = models.Invitation(
        email=email,
        role=data.role,
        token_hash=_hash_token(token),
        invited_by=admin["email"],
        created_at=now,
        expires_at=now + datetime.timedelta(hours=settings.INVITE_TTL_HOURS),
    )
    db.add(inv)
    db.flush()
    log_action(db, admin["email"], "invitation.create", "invitation", inv.id,
               {"email": email, "role": data.role})
    db.commit()

    link = _invite_link(token)
    background_tasks.add_task(
        send_email,
        build_invitation_email(email, data.role, admin["name"], link, settings.INVITE_TTL_HOURS),
        "invitación",
    )
    # El enlace se devuelve SOLO aquí, para que el admin pueda compartirlo por
    # WhatsApp si el correo no llega. No se puede recuperar después.
    return _invitation_out(inv, now, invite_url=link, email_sent=settings.email_enabled)


@router.get("/api/admin/invitations", response_model=List[InvitationOut])
def list_invitations(db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    now = utcnow()
    rows = db.query(models.Invitation).order_by(models.Invitation.created_at.desc()).limit(100).all()
    return [_invitation_out(inv, now) for inv in rows]


@router.delete("/api/admin/invitations/{invitation_id}", response_model=InvitationOut)
def revoke_invitation(invitation_id: int, db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    inv = db.get(models.Invitation, invitation_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Invitación no encontrada.")
    now = utcnow()
    if _invitation_status(inv, now) != "pendiente":
        raise HTTPException(status_code=409, detail="Solo se pueden revocar invitaciones pendientes.")
    inv.revoked_at = now
    log_action(db, admin["email"], "invitation.revoke", "invitation", inv.id, {"email": inv.email})
    db.commit()
    return _invitation_out(inv, now)


@router.get("/api/auth/invitations/{token}", response_model=InvitationInfo)
@limiter.limit("20/minute")
def get_invitation(request: Request, token: str, db: Session = Depends(get_db)):
    inv = _load_open_invitation(token, db)
    return {"email": inv.email, "role": inv.role, "expires_at": inv.expires_at}


@router.post("/api/auth/invitations/{token}/accept", response_model=TokenResponse)
@limiter.limit("5/minute; 20/hour")
def accept_invitation(request: Request, token: str, data: InvitationAccept, db: Session = Depends(get_db)):
    _require_privacy(data.accept_privacy)
    inv = _load_open_invitation(token, db)
    if db.query(models.User).filter(models.User.email == inv.email).first():
        raise HTTPException(status_code=409, detail="Ese correo ya tiene una cuenta. Inicia sesión.")

    now = utcnow()
    name = data.name.strip()
    user = models.User(
        email=inv.email,
        name=name,
        name_en=name,
        role=inv.role,
        status=roles.STATUS_ACTIVE,
        phone=_clean(data.phone),
        auth_provider="password",
        password_hash=hash_password(data.password),
        privacy_accepted_at=now,
        privacy_version=roles.PRIVACY_VERSION,
        invited_by=inv.invited_by,
        created_at=now,
    )
    db.add(user)
    inv.accepted_at = now
    log_action(db, inv.email, "invitation.accept", "invitation", inv.id, {"role": inv.role})
    db.commit()
    return session_response(user)


# ------------------------------------------------------------------------------
# Gestión de usuarios (solo admin)
# ------------------------------------------------------------------------------

def _user_admin_out(u: models.User) -> dict:
    return {
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "buyer_type": u.buyer_type,
        "status": u.status or roles.STATUS_ACTIVE,
        "company": u.company,
        "phone": u.phone,
        "country": u.country,
        "auth_provider": u.auth_provider or "password",
        "invited_by": u.invited_by,
        "created_at": u.created_at,
    }


@router.get("/api/admin/users", response_model=List[UserAdminOut])
def list_users(role: Optional[str] = None, db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    q = db.query(models.User)
    if role:
        q = q.filter(models.User.role == role)
    return [_user_admin_out(u) for u in q.order_by(models.User.created_at.desc()).all()]


@router.patch("/api/admin/users/{email}", response_model=UserAdminOut)
def update_user(email: str, data: UserAdminUpdate, db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    email = _norm_email(email)
    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    if email == admin["email"] and (
        (data.role and data.role != roles.ADMIN) or data.status == roles.STATUS_SUSPENDED
    ):
        raise HTTPException(status_code=409, detail="No puedes quitarte el rol de admin ni suspender tu propia cuenta.")

    changes = {}
    if data.role and data.role != user.role:
        changes["role"] = [user.role, data.role]
        user.role = data.role
    new_buyer_type = data.buyer_type if user.role == roles.COMPRADOR else None
    if user.role == roles.COMPRADOR and not (new_buyer_type or user.buyer_type):
        raise HTTPException(status_code=422, detail="Indica el tipo de comprador.")
    if user.role != roles.COMPRADOR and user.buyer_type:
        changes["buyer_type"] = [user.buyer_type, None]
        user.buyer_type = None
    elif new_buyer_type and new_buyer_type != user.buyer_type:
        changes["buyer_type"] = [user.buyer_type, new_buyer_type]
        user.buyer_type = new_buyer_type
    if data.status and data.status != user.status:
        changes["status"] = [user.status, data.status]
        user.status = data.status

    if changes:
        log_action(db, admin["email"], "user.update", "user", email, changes)
        db.commit()
    return _user_admin_out(user)


@router.get("/api/admin/audit", response_model=List[AuditOut])
def list_audit(
    limit: int = 100,
    entity: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: dict = Depends(admin_only),
):
    q = db.query(models.AuditLog)
    if entity:
        q = q.filter(models.AuditLog.entity == entity)
    return q.order_by(models.AuditLog.at.desc()).limit(max(1, min(limit, 500))).all()
