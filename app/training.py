"""Capacitaciones: catálogo público, lista de interés, ediciones e inscripciones.

Modelo operativo (aforo mínimo, porque se contrata un especialista):
1. El visitante se anota en la lista de interés (sin compromiso).
2. El staff abre una edición *tentativa* con cupo mínimo/máximo y fecha límite.
3. Los interesados separan cupo con un adelanto (Yape/transferencia, fuera del
   sistema); aquí solo se registra el estado del pago.
4. Al llegar al mínimo se avisa al staff por correo; a la fecha límite el staff
   confirma, reprograma o cancela. Los correos a participantes son manuales.

Los costos de cada edición (honorario, viáticos, insumos) nunca salen por la API
pública.
"""
import datetime
import math
from typing import List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app import models, roles
from app.audit import log_action
from app.auth import check_role
from app.database import get_db, settings
from app.notifications import (
    build_training_interest_email, build_training_minimum_email,
    build_training_participant_email, send_email, send_email_result,
)
from app.pricing import today_lima
from app.ratelimit import limiter
from app.timeutil import utcnow

router = APIRouter()
staff = check_role([roles.ADMIN, roles.COLABORADOR])

Categoria = Literal["cafe", "cacao", "tostado", "marketing", "origen", "corporativo"]
Formato = Literal["planta", "in_company", "gira"]
Nivel = Literal["inicial", "intermedio", "avanzado"]
EstadoCurso = Literal["borrador", "en_preparacion", "abierto", "cerrado"]
EstadoEdicion = Literal["tentativa", "confirmada", "reprogramada", "cancelada", "realizada"]
EstadoInteres = Literal["nuevo", "contactado", "inscrito", "descartado"]
EstadoPago = Literal["interesado", "separo", "pagado", "devuelto"]

# Ediciones que se muestran en la web (con fecha futura).
EDICIONES_PUBLICAS = ("tentativa", "confirmada", "reprogramada")
# Inscripciones que cuentan para el cupo mínimo.
PAGOS_QUE_CUENTAN = ("separo", "pagado")
# Días antes de la fecha límite en que el portal marca la alerta.
DIAS_ALERTA = 7


# ------------------------------------------------------------------------------
# Esquemas
# ------------------------------------------------------------------------------

class CursoTexto(BaseModel):
    titulo: str = Field(min_length=3, max_length=140)
    resumen: str = Field(default="", max_length=600)
    publico: str = Field(default="", max_length=300)
    aprendizajes: List[str] = Field(default_factory=list, max_length=12)
    temario: List[str] = Field(default_factory=list, max_length=20)
    incluye: List[str] = Field(default_factory=list, max_length=12)


class CursoContenido(BaseModel):
    es: CursoTexto
    en: CursoTexto


class CursoIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=60)
    categoria: Categoria
    formato: Formato
    nivel: Nivel = "inicial"
    duracion_horas: Optional[float] = Field(default=None, gt=0, le=200)
    precio_referencial_pen: Optional[float] = Field(default=None, ge=0, le=100000)
    estado: EstadoCurso = "en_preparacion"
    destacado: bool = False
    orden: int = 0
    imagen_url: Optional[str] = Field(default=None, max_length=500)
    contenido: CursoContenido


class InteresIn(BaseModel):
    curso_slug: Optional[str] = Field(default=None, max_length=60)
    edicion_id: Optional[int] = None
    tipo: Literal["individual", "corporativo"] = "individual"
    nombre: str = Field(min_length=2, max_length=120)
    email: Optional[EmailStr] = None
    whatsapp: Optional[str] = Field(default=None, max_length=30)
    empresa: Optional[str] = Field(default=None, max_length=140)
    ciudad: Optional[str] = Field(default=None, max_length=80)
    n_personas: Optional[int] = Field(default=None, ge=1, le=5000)
    mensaje: Optional[str] = Field(default=None, max_length=2000)
    idioma: Optional[Literal["es", "en", "ja"]] = None
    website: Optional[str] = None  # trampa antispam


class InteresUpdate(BaseModel):
    estado: EstadoInteres


class EdicionIn(BaseModel):
    curso_id: int
    fecha_inicio: datetime.date
    lugar: str = Field(default="Planta Wari, Ayacucho", max_length=200)
    cupo_minimo: int = Field(ge=1, le=500)
    cupo_maximo: int = Field(ge=1, le=500)
    fecha_limite_confirmacion: datetime.date
    precio_pen: float = Field(ge=0, le=100000)
    adelanto_pen: float = Field(default=0, ge=0, le=100000)
    honorario_especialista_pen: float = Field(default=0, ge=0, le=1000000)
    viaticos_pen: float = Field(default=0, ge=0, le=1000000)
    costos_fijos_pen: float = Field(default=0, ge=0, le=1000000)
    insumos_por_persona_pen: float = Field(default=0, ge=0, le=100000)
    estado: EstadoEdicion = "tentativa"
    notas: Optional[str] = Field(default=None, max_length=2000)


class CupoCalcIn(BaseModel):
    precio_pen: float = Field(ge=0)
    honorario_especialista_pen: float = Field(default=0, ge=0)
    viaticos_pen: float = Field(default=0, ge=0)
    costos_fijos_pen: float = Field(default=0, ge=0)
    insumos_por_persona_pen: float = Field(default=0, ge=0)


class InscripcionIn(BaseModel):
    edicion_id: int
    interes_id: Optional[int] = None
    nombre: Optional[str] = Field(default=None, max_length=120)
    email: Optional[EmailStr] = None
    whatsapp: Optional[str] = Field(default=None, max_length=30)
    estado_pago: EstadoPago = "interesado"
    monto_pagado_pen: float = Field(default=0, ge=0)
    notas: Optional[str] = Field(default=None, max_length=1000)


class InscripcionUpdate(BaseModel):
    estado_pago: Optional[EstadoPago] = None
    monto_pagado_pen: Optional[float] = Field(default=None, ge=0)
    asistio: Optional[bool] = None
    notas: Optional[str] = Field(default=None, max_length=1000)


class AvisoIn(BaseModel):
    tipo: Literal["confirmacion", "reprogramacion", "cancelacion", "recordatorio"]
    mensaje: str = Field(default="", max_length=3000)
    idioma: Literal["es", "en"] = "es"


# ------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------

def cupo_minimo_sugerido(precio: float, honorario: float, viaticos: float,
                         fijos: float, insumos: float) -> Optional[int]:
    """Personas necesarias para cubrir los costos fijos de la edición.
    None si el precio no cubre ni los insumos por persona."""
    contribucion = precio - insumos
    if contribucion <= 0:
        return None
    fijos_total = honorario + viaticos + fijos
    return max(1, math.ceil(fijos_total / contribucion)) if fijos_total > 0 else 1


def _separados(db: Session, edicion_id: int) -> int:
    return (
        db.query(models.Inscripcion)
        .filter(models.Inscripcion.edicion_id == edicion_id,
                models.Inscripcion.estado_pago.in_(PAGOS_QUE_CUENTAN))
        .count()
    )


def _texto(curso: models.Curso, locale: str) -> dict:
    contenido = curso.contenido or {}
    return contenido.get(locale) or contenido.get("en") or contenido.get("es") or {}


def _edicion_publica(db: Session, e: models.EdicionCurso) -> dict:
    return {
        "id": e.id,
        "fecha_inicio": e.fecha_inicio.isoformat(),
        "lugar": e.lugar,
        "cupo_minimo": e.cupo_minimo,
        "cupo_maximo": e.cupo_maximo,
        "separados": _separados(db, e.id),
        "fecha_limite_confirmacion": e.fecha_limite_confirmacion.isoformat(),
        "precio_pen": e.precio_pen,
        "adelanto_pen": e.adelanto_pen,
        "estado": e.estado,
    }


def _ediciones_publicas(db: Session, curso_id: int) -> list[dict]:
    rows = (
        db.query(models.EdicionCurso)
        .filter(models.EdicionCurso.curso_id == curso_id,
                models.EdicionCurso.estado.in_(EDICIONES_PUBLICAS),
                models.EdicionCurso.fecha_inicio >= today_lima())
        .order_by(models.EdicionCurso.fecha_inicio)
        .all()
    )
    return [_edicion_publica(db, e) for e in rows]


def _curso_publico(db: Session, c: models.Curso, locale: str, full: bool) -> dict:
    t = _texto(c, locale)
    data = {
        "slug": c.slug,
        "categoria": c.categoria,
        "formato": c.formato,
        "nivel": c.nivel,
        "duracion_horas": c.duracion_horas,
        "precio_referencial_pen": c.precio_referencial_pen,
        "estado": c.estado,
        "destacado": c.destacado,
        "imagen_url": c.imagen_url,
        "titulo": t.get("titulo", c.slug),
        "resumen": t.get("resumen", ""),
        "publico": t.get("publico", ""),
        "ediciones": _ediciones_publicas(db, c.id),
    }
    if full:
        data.update({
            "aprendizajes": t.get("aprendizajes", []),
            "temario": t.get("temario", []),
            "incluye": t.get("incluye", []),
        })
    return data


def _curso_admin(db: Session, c: models.Curso) -> dict:
    interesados = db.query(models.InteresCurso).filter(models.InteresCurso.curso_id == c.id)
    return {
        "id": c.id,
        "slug": c.slug,
        "categoria": c.categoria,
        "formato": c.formato,
        "nivel": c.nivel,
        "duracion_horas": c.duracion_horas,
        "precio_referencial_pen": c.precio_referencial_pen,
        "estado": c.estado,
        "destacado": c.destacado,
        "orden": c.orden,
        "imagen_url": c.imagen_url,
        "contenido": c.contenido,
        "interesados": interesados.count(),
        "interesados_activos": interesados.filter(models.InteresCurso.estado.in_(("nuevo", "contactado"))).count(),
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "actualizado_por": c.actualizado_por,
    }


def _edicion_admin(db: Session, e: models.EdicionCurso) -> dict:
    curso = db.get(models.Curso, e.curso_id)
    separados = _separados(db, e.id)
    hoy = today_lima()
    dias_limite = (e.fecha_limite_confirmacion - hoy).days
    alcanzo = separados >= e.cupo_minimo
    alerta = None
    if e.estado in ("tentativa", "reprogramada") and not alcanzo:
        if dias_limite < 0:
            alerta = "vencida"
        elif dias_limite <= DIAS_ALERTA:
            alerta = "por_vencer"
    inscripciones = (
        db.query(models.Inscripcion)
        .filter(models.Inscripcion.edicion_id == e.id)
        .order_by(models.Inscripcion.created_at)
        .all()
    )
    ingresos = sum(i.monto_pagado_pen for i in inscripciones if i.estado_pago in PAGOS_QUE_CUENTAN)
    fijos = e.honorario_especialista_pen + e.viaticos_pen + e.costos_fijos_pen
    return {
        **{col: getattr(e, col) for col in (
            "id", "curso_id", "lugar", "cupo_minimo", "cupo_maximo", "precio_pen", "adelanto_pen",
            "honorario_especialista_pen", "viaticos_pen", "costos_fijos_pen", "insumos_por_persona_pen",
            "estado", "notas",
        )},
        "fecha_inicio": e.fecha_inicio.isoformat(),
        "fecha_limite_confirmacion": e.fecha_limite_confirmacion.isoformat(),
        "curso_titulo": _texto(curso, "es").get("titulo", curso.slug) if curso else "—",
        "curso_slug": curso.slug if curso else None,
        "separados": separados,
        "alcanzo_minimo": alcanzo,
        "dias_para_limite": dias_limite,
        "alerta": alerta,
        "cupo_minimo_sugerido": cupo_minimo_sugerido(
            e.precio_pen, e.honorario_especialista_pen, e.viaticos_pen,
            e.costos_fijos_pen, e.insumos_por_persona_pen),
        # Resultado proyectado si se llena el cupo mínimo (y con los separados actuales).
        "resultado_minimo_pen": round(e.cupo_minimo * (e.precio_pen - e.insumos_por_persona_pen) - fijos, 2),
        "resultado_actual_pen": round(separados * (e.precio_pen - e.insumos_por_persona_pen) - fijos, 2),
        "cobrado_pen": round(ingresos, 2),
        "inscripciones": [_inscripcion_dict(i) for i in inscripciones],
    }


def _inscripcion_dict(i: models.Inscripcion) -> dict:
    return {
        "id": i.id,
        "edicion_id": i.edicion_id,
        "interes_id": i.interes_id,
        "nombre": i.nombre,
        "email": i.email,
        "whatsapp": i.whatsapp,
        "estado_pago": i.estado_pago,
        "monto_pagado_pen": i.monto_pagado_pen,
        "asistio": i.asistio,
        "notas": i.notas,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }


def _interes_dict(db: Session, i: models.InteresCurso) -> dict:
    curso = db.get(models.Curso, i.curso_id) if i.curso_id else None
    return {
        "id": i.id,
        "curso_id": i.curso_id,
        "curso_titulo": _texto(curso, "es").get("titulo") if curso else None,
        "edicion_id": i.edicion_id,
        "tipo": i.tipo,
        "nombre": i.nombre,
        "email": i.email,
        "whatsapp": i.whatsapp,
        "empresa": i.empresa,
        "ciudad": i.ciudad,
        "n_personas": i.n_personas,
        "mensaje": i.mensaje,
        "idioma": i.idioma,
        "estado": i.estado,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }


def _check_minimo(db: Session, e: models.EdicionCurso, background: BackgroundTasks) -> None:
    """Avisa al staff (una sola vez) cuando la edición llega al cupo mínimo."""
    if e.minimo_avisado_at or e.estado not in ("tentativa", "reprogramada"):
        return
    separados = _separados(db, e.id)
    if separados < e.cupo_minimo:
        return
    e.minimo_avisado_at = utcnow()
    db.commit()
    curso = db.get(models.Curso, e.curso_id)
    background.add_task(send_email, build_training_minimum_email(
        _texto(curso, "es").get("titulo", curso.slug), e, separados), "capacitacion_minimo")


def _validar_edicion(data: EdicionIn, db: Session) -> None:
    if not db.get(models.Curso, data.curso_id):
        raise HTTPException(status_code=404, detail="Curso no encontrado")
    if data.cupo_maximo < data.cupo_minimo:
        raise HTTPException(status_code=422, detail="El cupo máximo no puede ser menor al mínimo.")
    if data.fecha_limite_confirmacion > data.fecha_inicio:
        raise HTTPException(status_code=422, detail="La fecha límite de confirmación debe ser antes del inicio.")
    if data.adelanto_pen > data.precio_pen:
        raise HTTPException(status_code=422, detail="El adelanto no puede ser mayor al precio.")


# ------------------------------------------------------------------------------
# Público
# ------------------------------------------------------------------------------

@router.get("/api/cursos")
def list_cursos(locale: str = "es", db: Session = Depends(get_db)):
    rows = (
        db.query(models.Curso)
        .filter(models.Curso.estado != "borrador")
        .order_by(models.Curso.orden, models.Curso.id)
        .all()
    )
    return [_curso_publico(db, c, locale, full=False) for c in rows]


@router.get("/api/cursos/{slug}")
def get_curso(slug: str, locale: str = "es", db: Session = Depends(get_db)):
    c = db.query(models.Curso).filter(models.Curso.slug == slug, models.Curso.estado != "borrador").first()
    if not c:
        raise HTTPException(status_code=404, detail="Curso no encontrado")
    return _curso_publico(db, c, locale, full=True)


@router.post("/api/cursos/interes")
@limiter.limit("5/minute; 30/hour")
def registrar_interes(request: Request, data: InteresIn, background_tasks: BackgroundTasks,
                      db: Session = Depends(get_db)):
    ok = {"status": "success"}
    if data.website:  # bot: se responde igual pero no se guarda
        return ok
    if not data.email and not data.whatsapp:
        raise HTTPException(status_code=422, detail="Deja un correo o un WhatsApp para contactarte.")

    curso = None
    if data.curso_slug:
        curso = db.query(models.Curso).filter(models.Curso.slug == data.curso_slug,
                                              models.Curso.estado != "borrador").first()
        if not curso:
            raise HTTPException(status_code=404, detail="Curso no encontrado")
    edicion = None
    if data.edicion_id:
        edicion = db.get(models.EdicionCurso, data.edicion_id)
        if not edicion or (curso and edicion.curso_id != curso.id) or edicion.estado not in EDICIONES_PUBLICAS:
            raise HTTPException(status_code=404, detail="Fecha no disponible")
        if not curso:
            curso = db.get(models.Curso, edicion.curso_id)

    interes = models.InteresCurso(
        curso_id=curso.id if curso else None,
        edicion_id=edicion.id if edicion else None,
        tipo=data.tipo,
        nombre=data.nombre.strip(),
        email=str(data.email) if data.email else None,
        whatsapp=(data.whatsapp or "").strip() or None,
        empresa=(data.empresa or "").strip() or None,
        ciudad=(data.ciudad or "").strip() or None,
        n_personas=data.n_personas,
        mensaje=(data.mensaje or "").strip() or None,
        idioma=data.idioma,
    )
    db.add(interes)
    db.commit()
    db.refresh(interes)

    titulo = _texto(curso, "es").get("titulo", curso.slug) if curso else None
    fecha = edicion.fecha_inicio.isoformat() if edicion else None
    background_tasks.add_task(send_email, build_training_interest_email(interes, titulo, fecha), "capacitacion_interes")
    return ok


# ------------------------------------------------------------------------------
# Staff: cursos
# ------------------------------------------------------------------------------

@router.get("/api/admin/cursos")
def admin_list_cursos(db: Session = Depends(get_db), user: dict = Depends(staff)):
    rows = db.query(models.Curso).order_by(models.Curso.orden, models.Curso.id).all()
    return [_curso_admin(db, c) for c in rows]


@router.post("/api/admin/cursos")
def admin_create_curso(data: CursoIn, db: Session = Depends(get_db), user: dict = Depends(staff)):
    if db.query(models.Curso).filter(models.Curso.slug == data.slug).first():
        raise HTTPException(status_code=409, detail="Ya existe un curso con ese slug.")
    c = models.Curso(**data.model_dump(exclude={"contenido"}), contenido=data.contenido.model_dump(),
                     actualizado_por=user["email"], updated_at=utcnow())
    db.add(c)
    db.flush()
    log_action(db, user["email"], "curso.create", "curso", c.id, {"slug": c.slug})
    db.commit()
    db.refresh(c)
    return _curso_admin(db, c)


@router.put("/api/admin/cursos/{curso_id}")
def admin_update_curso(curso_id: int, data: CursoIn, db: Session = Depends(get_db), user: dict = Depends(staff)):
    c = db.get(models.Curso, curso_id)
    if not c:
        raise HTTPException(status_code=404, detail="Curso no encontrado")
    dup = db.query(models.Curso).filter(models.Curso.slug == data.slug, models.Curso.id != curso_id).first()
    if dup:
        raise HTTPException(status_code=409, detail="Ya existe un curso con ese slug.")
    for k, v in data.model_dump(exclude={"contenido"}).items():
        setattr(c, k, v)
    c.contenido = data.contenido.model_dump()
    c.actualizado_por = user["email"]
    c.updated_at = utcnow()
    log_action(db, user["email"], "curso.update", "curso", c.id, {"slug": c.slug, "estado": c.estado})
    db.commit()
    return _curso_admin(db, c)


# ------------------------------------------------------------------------------
# Staff: interesados
# ------------------------------------------------------------------------------

@router.get("/api/admin/cursos-interes")
def admin_list_intereses(curso_id: Optional[int] = None, estado: Optional[EstadoInteres] = None,
                         tipo: Optional[Literal["individual", "corporativo"]] = None,
                         db: Session = Depends(get_db), user: dict = Depends(staff)):
    q = db.query(models.InteresCurso)
    if curso_id is not None:
        q = q.filter(models.InteresCurso.curso_id == curso_id)
    if estado:
        q = q.filter(models.InteresCurso.estado == estado)
    if tipo:
        q = q.filter(models.InteresCurso.tipo == tipo)
    return [_interes_dict(db, i) for i in q.order_by(models.InteresCurso.created_at.desc()).limit(500).all()]


@router.put("/api/admin/cursos-interes/{interes_id}")
def admin_update_interes(interes_id: int, data: InteresUpdate, db: Session = Depends(get_db),
                         user: dict = Depends(staff)):
    i = db.get(models.InteresCurso, interes_id)
    if not i:
        raise HTTPException(status_code=404, detail="Registro no encontrado")
    i.estado = data.estado
    db.commit()
    return _interes_dict(db, i)


# ------------------------------------------------------------------------------
# Staff: ediciones
# ------------------------------------------------------------------------------

@router.post("/api/admin/ediciones/cupo-minimo")
def admin_calc_cupo(data: CupoCalcIn, user: dict = Depends(staff)):
    sugerido = cupo_minimo_sugerido(data.precio_pen, data.honorario_especialista_pen, data.viaticos_pen,
                                    data.costos_fijos_pen, data.insumos_por_persona_pen)
    return {
        "cupo_minimo_sugerido": sugerido,
        "costos_fijos_total_pen": data.honorario_especialista_pen + data.viaticos_pen + data.costos_fijos_pen,
        "contribucion_por_persona_pen": data.precio_pen - data.insumos_por_persona_pen,
    }


@router.get("/api/admin/ediciones")
def admin_list_ediciones(curso_id: Optional[int] = None, db: Session = Depends(get_db),
                         user: dict = Depends(staff)):
    q = db.query(models.EdicionCurso)
    if curso_id is not None:
        q = q.filter(models.EdicionCurso.curso_id == curso_id)
    return [_edicion_admin(db, e) for e in q.order_by(models.EdicionCurso.fecha_inicio.desc()).all()]


@router.post("/api/admin/ediciones")
def admin_create_edicion(data: EdicionIn, db: Session = Depends(get_db), user: dict = Depends(staff)):
    _validar_edicion(data, db)
    e = models.EdicionCurso(**data.model_dump(), creado_por=user["email"])
    db.add(e)
    curso = db.get(models.Curso, data.curso_id)
    # Un curso con fecha publicada deja de estar "en preparación".
    if curso.estado == "en_preparacion" and data.estado in EDICIONES_PUBLICAS:
        curso.estado = "abierto"
    db.flush()
    log_action(db, user["email"], "edicion.create", "edicion_curso", e.id,
               {"curso": curso.slug, "fecha": e.fecha_inicio.isoformat()})
    db.commit()
    db.refresh(e)
    return _edicion_admin(db, e)


@router.put("/api/admin/ediciones/{edicion_id}")
def admin_update_edicion(edicion_id: int, data: EdicionIn, background_tasks: BackgroundTasks,
                         db: Session = Depends(get_db), user: dict = Depends(staff)):
    e = db.get(models.EdicionCurso, edicion_id)
    if not e:
        raise HTTPException(status_code=404, detail="Edición no encontrada")
    _validar_edicion(data, db)
    for k, v in data.model_dump().items():
        setattr(e, k, v)
    log_action(db, user["email"], "edicion.update", "edicion_curso", e.id, {"estado": e.estado})
    db.commit()
    _check_minimo(db, e, background_tasks)
    return _edicion_admin(db, e)


@router.post("/api/admin/ediciones/{edicion_id}/avisar")
def admin_avisar_participantes(edicion_id: int, data: AvisoIn, db: Session = Depends(get_db),
                               user: dict = Depends(staff)):
    """Correo manual a los inscritos que separaron o pagaron."""
    e = db.get(models.EdicionCurso, edicion_id)
    if not e:
        raise HTTPException(status_code=404, detail="Edición no encontrada")
    curso = db.get(models.Curso, e.curso_id)
    destinatarios = sorted({
        i.email for i in db.query(models.Inscripcion).filter(
            models.Inscripcion.edicion_id == e.id,
            models.Inscripcion.estado_pago.in_(PAGOS_QUE_CUENTAN)).all()
        if i.email
    })
    if not destinatarios:
        raise HTTPException(status_code=422, detail="No hay inscritos con correo que hayan separado o pagado.")
    titulo = _texto(curso, data.idioma).get("titulo", curso.slug)
    enviados, fallidos = 0, []
    for email in destinatarios:
        ok, _ = send_email_result(
            build_training_participant_email(email, titulo, e, data.tipo, data.mensaje, data.idioma,
                                             reply_to=user["email"]),
            "capacitacion_aviso")
        if ok:
            enviados += 1
        else:
            fallidos.append(email)
    log_action(db, user["email"], "edicion.notify", "edicion_curso", e.id,
               {"tipo": data.tipo, "enviados": enviados, "total": len(destinatarios)})
    db.commit()
    return {"enviados": enviados, "fallidos": fallidos}


# ------------------------------------------------------------------------------
# Staff: inscripciones
# ------------------------------------------------------------------------------

@router.post("/api/admin/inscripciones")
def admin_create_inscripcion(data: InscripcionIn, background_tasks: BackgroundTasks,
                             db: Session = Depends(get_db), user: dict = Depends(staff)):
    e = db.get(models.EdicionCurso, data.edicion_id)
    if not e:
        raise HTTPException(status_code=404, detail="Edición no encontrada")
    nombre, email, whatsapp = data.nombre, str(data.email) if data.email else None, data.whatsapp
    interes = None
    if data.interes_id:
        interes = db.get(models.InteresCurso, data.interes_id)
        if not interes:
            raise HTTPException(status_code=404, detail="Interesado no encontrado")
        dup = db.query(models.Inscripcion).filter(models.Inscripcion.edicion_id == e.id,
                                                  models.Inscripcion.interes_id == interes.id).first()
        if dup:
            raise HTTPException(status_code=409, detail="Esa persona ya está inscrita en esta edición.")
        nombre = nombre or interes.nombre
        email = email or interes.email
        whatsapp = whatsapp or interes.whatsapp
        interes.estado = "inscrito"
    if not nombre:
        raise HTTPException(status_code=422, detail="Falta el nombre del participante.")
    activos = db.query(models.Inscripcion).filter(
        models.Inscripcion.edicion_id == e.id, models.Inscripcion.estado_pago != "devuelto").count()
    if activos >= e.cupo_maximo:
        raise HTTPException(status_code=409, detail="La edición ya llegó al cupo máximo.")
    i = models.Inscripcion(edicion_id=e.id, interes_id=interes.id if interes else None, nombre=nombre,
                           email=email, whatsapp=whatsapp, estado_pago=data.estado_pago,
                           monto_pagado_pen=data.monto_pagado_pen, notas=data.notas)
    db.add(i)
    db.commit()
    db.refresh(i)
    _check_minimo(db, e, background_tasks)
    return _inscripcion_dict(i)


@router.put("/api/admin/inscripciones/{inscripcion_id}")
def admin_update_inscripcion(inscripcion_id: int, data: InscripcionUpdate, background_tasks: BackgroundTasks,
                             db: Session = Depends(get_db), user: dict = Depends(staff)):
    i = db.get(models.Inscripcion, inscripcion_id)
    if not i:
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(i, k, v)
    db.commit()
    e = db.get(models.EdicionCurso, i.edicion_id)
    _check_minimo(db, e, background_tasks)
    return _inscripcion_dict(i)
