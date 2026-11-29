"""Avisos por correo de las consultas del formulario web (vía API de Resend).

Se usa HTTPS porque Railway bloquea SMTP saliente en los planes Free/Trial/Hobby.
Un fallo aquí nunca debe afectar al visitante: la consulta ya está guardada en la
BD antes de intentar el envío, así que los errores solo se registran en el log.
"""
import json
import logging
import urllib.error
import urllib.request

from app.database import settings

logger = logging.getLogger("uvicorn.error")

RESEND_URL = "https://api.resend.com/emails"


def _one_line(value: str) -> str:
    return " ".join(value.split())


def build_contact_email(contact) -> dict:
    """Arma el correo interno; `reply_to` permite responderle directo al cliente."""
    rows = [
        ("Nombre", contact.name),
        ("Correo", contact.email),
        ("Empresa", contact.company),
        ("País", contact.country),
        ("Interés", contact.product_interest),
        ("Volumen", f"{contact.volume_tons} TM" if contact.volume_tons is not None else None),
    ]
    summary = "\n".join(f"{label}: {value}" for label, value in rows if value)
    # Sin correo no se envía `reply_to`: el contacto va por teléfono dentro del detalle.
    reply_to = {"reply_to": contact.email} if contact.email else {}
    return {
        "from": settings.CONTACT_EMAIL_FROM,
        "to": settings.contact_email_to_list,
        **reply_to,
        "subject": _one_line(f"Nueva consulta web: {contact.name} - {contact.product_interest}")[:150],
        "text": f"{summary}\n\nDetalle:\n{contact.message}\n",
    }


def send_contact_notification(contact) -> None:
    if not settings.contact_email_enabled:
        logger.warning("Aviso de contacto omitido: faltan variables de correo.")
        return

    request = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(build_contact_email(contact)).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
            # El User-Agent por defecto de urllib puede ser rechazado por el WAF.
            "User-Agent": "wari-trading-backend/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except urllib.error.HTTPError as exc:
        detail = exc.read(300).decode("utf-8", "replace")
        logger.error("Resend rechazó el aviso de contacto (%s): %s", exc.code, detail)
    except Exception as exc:
        logger.error("No se pudo enviar el aviso de contacto: %s", exc)


# ==============================================================================
# Correos transaccionales del portal (invitaciones y alertas al admin)
# ==============================================================================

def send_email(payload: dict, kind: str) -> None:
    """Envía un correo por Resend. Nunca lanza: los errores solo se registran."""
    send_email_result(payload, kind)


def send_email_result(payload: dict, kind: str) -> tuple[bool, str]:
    """Como send_email, pero informa si salió: (ok, detalle). Para envíos que el
    usuario espera ver confirmados (p. ej. una cotización a un cliente)."""
    if not settings.email_enabled or not payload.get("to"):
        logger.warning("Correo '%s' omitido: faltan variables de correo o destinatario.", kind)
        return False, "El envío de correos no está configurado (RESEND_API_KEY / CONTACT_EMAIL_FROM)."
    payload = {"from": settings.CONTACT_EMAIL_FROM, **payload}
    request = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "wari-trading-backend/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20):
            pass
        return True, ""
    except urllib.error.HTTPError as exc:
        detail = exc.read(300).decode("utf-8", "replace")
        logger.error("Resend rechazó el correo '%s' (%s): %s", kind, exc.code, detail)
        return False, f"El servicio de correo rechazó el envío ({exc.code})."
    except Exception as exc:
        logger.error("No se pudo enviar el correo '%s': %s", kind, exc)
        return False, "No se pudo conectar con el servicio de correo."


ROLE_LABELS = {
    "admin": ("Administrador", "Administrator"),
    "colaborador": ("Colaborador", "Team member"),
    "almacen": ("Almacén", "Warehouse"),
    "socio": ("Socio productor", "Partner producer"),
    "comprador": ("Comprador", "Buyer"),
}


def build_invitation_email(email: str, role: str, invited_by_name: str, link: str, ttl_hours: int) -> dict:
    es, en = ROLE_LABELS.get(role, (role, role))
    text = (
        f"Hola,\n\n{invited_by_name} te invitó al portal interno de Wari Trading Foods "
        f"con el rol: {es}.\n\n"
        f"Para activar tu cuenta abre este enlace (vence en {ttl_hours} horas):\n{link}\n\n"
        "Si no esperabas esta invitación, ignora este correo.\n\n"
        "---\n\n"
        f"Hi,\n\n{invited_by_name} invited you to the Wari Trading Foods internal portal "
        f"as: {en}.\n\nActivate your account here (expires in {ttl_hours} hours):\n{link}\n"
    )
    return {
        "to": [email],
        "subject": "Invitación al portal Wari Trading Foods / Portal invitation",
        "text": text,
    }


def build_new_account_alert(user) -> dict:
    es, _ = ROLE_LABELS.get(user.role, (user.role, user.role))
    if user.role == "comprador" and user.buyer_type:
        es += " (por volumen)" if user.buyer_type == "volumen" else " (producto final / maquila)"
    rows = [
        ("Nombre", user.name),
        ("Correo", user.email),
        ("Rol", es),
        ("Empresa", user.company),
        ("Teléfono", user.phone),
        ("País", user.country),
    ]
    summary = "\n".join(f"{label}: {value}" for label, value in rows if value)
    return {
        "to": settings.admin_notify_list,
        "reply_to": user.email,
        "subject": _one_line(f"Nuevo registro en el portal: {user.name} - {es}")[:150],
        "text": f"Se registró una cuenta nueva (ya está activa):\n\n{summary}\n\n"
                f"Revísala en {settings.PUBLIC_SITE_URL.rstrip('/')}/es/portal/users\n",
    }


def build_quote_email(q, pdf_bytes: bytes, to: list[str], cc: list[str], lang: str, message: str,
                      sender_name: str, reply_to: str) -> dict:
    """Correo al cliente con la cotización en PDF adjunta."""
    import base64

    total = f"{'US$' if q.moneda == 'USD' else 'S/'} {q.total_moneda:,.2f}"
    if lang == "en":
        subject = f"Quotation {q.numero} - Wari Trading Foods"
        body = (message.strip() + "\n\n" if message.strip() else
                f"Dear {q.cliente_nombre},\n\nPlease find attached our quotation {q.numero}.\n\n")
        body += f"Total: {total}\nValid for {q.validez_dias} days.\n\nBest regards,\n{sender_name}\nWari Trading Foods"
    else:
        subject = f"Cotización {q.numero} - Wari Trading Foods"
        body = (message.strip() + "\n\n" if message.strip() else
                f"Estimado(a) {q.cliente_nombre}:\n\nAdjuntamos la cotización {q.numero}.\n\n")
        body += f"Total: {total}\nVálida por {q.validez_dias} días.\n\nSaludos cordiales,\n{sender_name}\nWari Trading Foods"
    payload = {
        "to": to,
        "subject": subject,
        "text": body,
        "attachments": [{"filename": f"{q.numero}.pdf", "content": base64.b64encode(pdf_bytes).decode("ascii")}],
    }
    if cc:
        payload["cc"] = cc
    if reply_to:
        payload["reply_to"] = reply_to
    return payload


# ==============================================================================
# Capacitaciones (ver app/training.py)
# ==============================================================================

def _portal_link(path: str) -> str:
    return f"{settings.PUBLIC_SITE_URL.rstrip('/')}/es/portal/{path}"


def build_training_interest_email(interes, curso_titulo: str | None, fecha: str | None) -> dict:
    """Aviso interno: alguien se anotó en la lista de interés."""
    tipo = "corporativo" if interes.tipo == "corporativo" else "individual"
    rows = [
        ("Curso", curso_titulo or "Capacitación a medida (sin curso específico)"),
        ("Fecha elegida", fecha),
        ("Tipo", tipo),
        ("Nombre", interes.nombre),
        ("Empresa", interes.empresa),
        ("N.° de personas", interes.n_personas),
        ("Correo", interes.email),
        ("WhatsApp", interes.whatsapp),
        ("Ciudad", interes.ciudad),
        ("Idioma del sitio", interes.idioma),
    ]
    summary = "\n".join(f"{label}: {value}" for label, value in rows if value)
    payload = {
        "to": settings.contact_email_to_list,
        "subject": _one_line(f"Interés en capacitación: {curso_titulo or 'a medida'} ({tipo})")[:150],
        "text": f"{summary}\n\nMensaje:\n{interes.mensaje or '—'}\n\n"
                f"Gestiónalo en {_portal_link('capacitaciones')}\n",
    }
    if interes.email:
        payload["reply_to"] = interes.email
    return payload


def build_training_minimum_email(curso_titulo: str, edicion, separados: int) -> dict:
    """Aviso interno: la edición llegó al cupo mínimo (ya se puede contratar al especialista)."""
    return {
        "to": settings.contact_email_to_list,
        "subject": _one_line(f"Cupo mínimo alcanzado: {curso_titulo} ({edicion.fecha_inicio.isoformat()})")[:150],
        "text": (
            f"La edición de \"{curso_titulo}\" del {edicion.fecha_inicio.isoformat()} ya tiene "
            f"{separados} cupos separados o pagados (mínimo {edicion.cupo_minimo}, máximo {edicion.cupo_maximo}).\n\n"
            "Siguiente paso: confirmar al especialista, pasar la edición a \"confirmada\" y avisar a los "
            f"participantes desde el portal:\n{_portal_link('capacitaciones')}\n"
        ),
    }


_AVISO_TEXTOS = {
    "es": {
        "confirmacion": ("Curso confirmado", "Tu curso está confirmado. Te esperamos."),
        "reprogramacion": ("Curso reprogramado", "No llegamos al cupo mínimo en la fecha prevista y reprogramamos el curso. Tu cupo separado se mantiene para la nueva fecha."),
        "cancelacion": ("Curso cancelado", "Lamentablemente el curso no llegó al cupo mínimo y se canceló. Te devolveremos el adelanto; nos comunicaremos contigo para coordinar."),
        "recordatorio": ("Recordatorio de curso", "Te recordamos los datos de tu curso."),
        "fecha": "Fecha", "lugar": "Lugar", "firma": "Equipo de capacitaciones\nWari Trading Foods",
    },
    "en": {
        "confirmacion": ("Course confirmed", "Your course is confirmed. We look forward to seeing you."),
        "reprogramacion": ("Course rescheduled", "We did not reach the minimum group size for the planned date, so the course has been rescheduled. Your reserved seat is kept for the new date."),
        "cancelacion": ("Course cancelled", "Unfortunately the course did not reach the minimum group size and has been cancelled. We will refund your deposit and contact you to arrange it."),
        "recordatorio": ("Course reminder", "Here is a reminder of your course details."),
        "fecha": "Date", "lugar": "Venue", "firma": "Training team\nWari Trading Foods",
    },
}


def build_training_participant_email(to: str, curso_titulo: str, edicion, tipo: str, mensaje: str,
                                     lang: str, reply_to: str | None = None) -> dict:
    """Correo manual del staff a un participante (confirmación, reprogramación, etc.)."""
    t = _AVISO_TEXTOS["en" if lang == "en" else "es"]
    asunto, cuerpo = t[tipo]
    texto = (
        f"{cuerpo}\n\n"
        f"{curso_titulo}\n"
        f"{t['fecha']}: {edicion.fecha_inicio.isoformat()}\n"
        f"{t['lugar']}: {edicion.lugar}\n\n"
        + (mensaje.strip() + "\n\n" if mensaje.strip() else "")
        + t["firma"]
    )
    payload = {
        "to": [to],
        "subject": _one_line(f"{asunto}: {curso_titulo}")[:150],
        "text": texto,
    }
    if reply_to:
        payload["reply_to"] = reply_to
    return payload
