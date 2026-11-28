"""Cotizador de producto final y maquila.

Permisos (decididos con el negocio):
- admin: todo. Ve y edita la ficha de costos (líneas, margen, precio final).
- colaborador: crea cotizaciones con el costeo por defecto y ve SOLO precios
  (nunca costos ni márgenes). No edita ni borra: eso lo hace el admin.

Ítems (JSON en cotizaciones.items):
  {producto, descripcion, modalidad, kg, unidades, peso_unidad_g, molido,
   porcentaje_cacao, precio_mp_skg, margen_pct, precio_manual,
   lineas: [{key, concepto, detalle, cantidad, unidad, costo_unitario, monto}],
   costo_total, precio_total, utilidad, precio_kg, precio_unidad, avisos}
Todo en S/; el total en la moneda de la cotización = total_pen ÷ tipo_cambio.
"""
import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app import models, roles
from app.audit import log_action
from app.auth import check_role
from app.database import get_db, settings
from app.notifications import build_quote_email, send_email_result
from app.quote_pdf import build_quote_pdf
from app.pricing import today_lima
from app.quoting import DEFAULT_PARAMS, PRODUCT_CODES, calculate_item, default_description, merged_params, summarize
from app.timeutil import utcnow

router = APIRouter()

staff = check_role([roles.ADMIN, roles.COLABORADOR])
admin_only = check_role([roles.ADMIN])

ProductCode = Literal["cafe_tostado", "pasta_cacao", "chocolate", "otro"]
Modalidad = Literal["producto_final", "maquila"]
COST_FIELDS = ("lineas", "costo_total", "margen_pct", "utilidad", "precio_mp_skg", "kg_materia_prima")


# ------------------------------------------------------------------------------
# Esquemas
# ------------------------------------------------------------------------------

class QuoteLine(BaseModel):
    key: Optional[str] = None
    concepto: str = Field(min_length=1, max_length=160)
    detalle: Optional[str] = Field(default="", max_length=300)
    cantidad: float = Field(ge=0, lt=10_000_000)
    unidad: str = Field(default="", max_length=20)
    costo_unitario: float = Field(ge=0, lt=10_000_000)


class QuoteItemIn(BaseModel):
    producto: ProductCode
    descripcion: str = Field(default="", max_length=300)
    modalidad: Modalidad = "producto_final"
    kg: Optional[float] = Field(default=None, gt=0, lt=1_000_000)
    unidades: Optional[int] = Field(default=None, gt=0, lt=10_000_000)
    peso_unidad_g: Optional[float] = Field(default=None, gt=0, lt=100_000)
    molido: bool = False
    porcentaje_cacao: Optional[float] = Field(default=None, ge=0, le=100)
    precio_mp_skg: Optional[float] = Field(default=None, ge=0, lt=1000)
    margen_pct: Optional[float] = Field(default=None, ge=0, le=95)
    precio_manual: Optional[float] = Field(default=None, gt=0, lt=100_000_000)
    # Solo admin: ficha de costos editada. Si falta, se calcula con los parámetros.
    lineas: Optional[List[QuoteLine]] = None


class QuoteIn(BaseModel):
    cliente_nombre: str = Field(min_length=2, max_length=160)
    cliente_empresa: Optional[str] = Field(default=None, max_length=160)
    cliente_email: Optional[EmailStr] = None
    cliente_pais: Optional[str] = Field(default=None, max_length=80)
    cliente_doc: Optional[str] = Field(default=None, max_length=40)
    moneda: Literal["PEN", "USD"] = "PEN"
    tipo_cambio: Optional[float] = Field(default=None, gt=2, lt=6)
    validez_dias: int = Field(default=15, ge=1, le=120)
    condiciones: Optional[str] = Field(default=None, max_length=2000)
    notas_internas: Optional[str] = Field(default=None, max_length=2000)
    estado: Literal["borrador", "enviada", "aceptada", "rechazada"] = "borrador"
    items: List[QuoteItemIn] = Field(min_length=1, max_length=30)
    origen: Literal["manual", "correo"] = "manual"
    texto_origen: Optional[str] = Field(default=None, max_length=30_000)


# ------------------------------------------------------------------------------
# Utilidades
# ------------------------------------------------------------------------------

def _params(db: Session, product: str) -> dict:
    row = db.get(models.ParametroCosteo, product)
    return merged_params(row.data if row else None, product)


def _today_mp_price(db: Session, mp_product: str) -> Optional[float]:
    """Precio de la materia prima publicado HOY (nunca el de ayer)."""
    row = (
        db.query(models.PrecioDiario)
        .filter(models.PrecioDiario.fecha == today_lima(), models.PrecioDiario.producto == mp_product)
        .order_by(models.PrecioDiario.id.desc())
        .first()
    )
    return row.compra_publicada_skg if row else None


def _today_fx(db: Session) -> Optional[float]:
    row = (
        db.query(models.PrecioDiario)
        .filter(models.PrecioDiario.fecha == today_lima())
        .order_by(models.PrecioDiario.id.desc())
        .first()
    )
    return row.tipo_cambio if row else None


def _build_item(db: Session, item: QuoteItemIn, allow_cost_edits: bool) -> dict:
    """Calcula o recalcula un ítem. El servidor siempre rehace los montos y totales."""
    if item.producto == "otro":
        if not allow_cost_edits or not item.lineas:
            raise HTTPException(status_code=422, detail="Los productos 'otro' los cotiza el admin línea por línea.")
        kg = item.kg or 0
        lines = [_line_out(l) for l in item.lineas]
        out = summarize(lines, item.margen_pct or 0, item.precio_manual, kg=kg, unidades=item.unidades or 0)
        out.update({"producto": "otro", "modalidad": item.modalidad, "kg": kg, "unidades": item.unidades,
                    "peso_unidad_g": item.peso_unidad_g, "avisos": []})
    else:
        params = _params(db, item.producto)
        if item.kg is None and item.unidades is None:
            raise HTTPException(status_code=422, detail="Indica los kilos o las unidades de cada ítem.")
        precio_mp = item.precio_mp_skg if (allow_cost_edits and item.precio_mp_skg is not None) else _today_mp_price(db, params["materia_prima"])
        base = calculate_item(
            item.producto, params,
            modalidad=item.modalidad, kg=item.kg, unidades=item.unidades,
            peso_unidad_g=item.peso_unidad_g, molido=item.molido,
            porcentaje_cacao=item.porcentaje_cacao, precio_mp_skg=precio_mp,
            margen_pct=item.margen_pct if allow_cost_edits else None,
        )
        if allow_cost_edits and item.lineas is not None:
            lines = [_line_out(l) for l in item.lineas]
            out = {**base, **summarize(lines, item.margen_pct if item.margen_pct is not None else base["margen_pct"],
                                       item.precio_manual, kg=base["kg"], unidades=base["unidades"])}
        elif allow_cost_edits and item.precio_manual:
            out = {**base, **summarize(base["lineas"], base["margen_pct"], item.precio_manual, kg=base["kg"], unidades=base["unidades"])}
        else:
            out = base
    out["descripcion"] = item.descripcion or _default_description(item, out)
    out["precio_manual"] = item.precio_manual if allow_cost_edits else None
    return out


def _line_out(l: QuoteLine) -> dict:
    return {
        "key": l.key or "manual",
        "concepto": l.concepto,
        "detalle": l.detalle or "",
        "cantidad": l.cantidad,
        "unidad": l.unidad,
        "costo_unitario": l.costo_unitario,
        "monto": round(l.cantidad * l.costo_unitario, 2),
    }


def _default_description(item: QuoteItemIn, out: dict) -> str:
    return default_description({**out, "modalidad": item.modalidad, "molido": item.molido}, "es")


def _strip_costs(item: dict) -> dict:
    """Lo que puede ver un colaborador: sin costos ni márgenes."""
    return {k: v for k, v in item.items() if k not in COST_FIELDS}


def _quote_out(q: models.Cotizacion, role: str) -> dict:
    items = q.items if role == roles.ADMIN else [_strip_costs(i) for i in q.items]
    out = {
        "id": q.id, "numero": q.numero, "fecha": q.fecha.isoformat(), "estado": q.estado,
        "cliente_nombre": q.cliente_nombre, "cliente_empresa": q.cliente_empresa,
        "cliente_email": q.cliente_email, "cliente_pais": q.cliente_pais, "cliente_doc": q.cliente_doc,
        "moneda": q.moneda, "tipo_cambio": q.tipo_cambio, "validez_dias": q.validez_dias,
        "vence": (q.fecha + datetime.timedelta(days=q.validez_dias)).isoformat(),
        "condiciones": q.condiciones, "items": items,
        "total_pen": q.total_pen, "total_moneda": q.total_moneda,
        "origen": q.origen, "creado_por": q.creado_por, "created_at": q.created_at,
        "actualizado_por": q.actualizado_por, "updated_at": q.updated_at,
    }
    out["enviado_at"] = q.enviado_at
    out["enviado_a"] = q.enviado_a
    if role == roles.ADMIN:
        out["notas_internas"] = q.notas_internas
        out["texto_origen"] = q.texto_origen
        out["costo_total_pen"] = round(sum(float(i.get("costo_total") or 0) for i in q.items), 2)
    return out


def _totals(items: list[dict], moneda: str, fx: Optional[float]) -> tuple[float, float]:
    total_pen = round(sum(float(i["precio_total"]) for i in items), 2)
    if moneda == "USD":
        if not fx:
            raise HTTPException(status_code=422, detail="Para cotizar en dólares indica el tipo de cambio (o publica el precio del día).")
        return total_pen, round(total_pen / fx, 2)
    return total_pen, total_pen


def _next_number(db: Session, fecha: datetime.date) -> str:
    prefix = f"COT-{fecha.year}-"
    last = (
        db.query(models.Cotizacion.numero)
        .filter(models.Cotizacion.numero.like(f"{prefix}%"))
        .order_by(models.Cotizacion.numero.desc())
        .first()
    )
    n = int(last[0].rsplit("-", 1)[1]) + 1 if last else 1
    return f"{prefix}{n:04d}"


# ------------------------------------------------------------------------------
# Catálogo, parámetros y cálculo
# ------------------------------------------------------------------------------

@router.get("/api/cotizador/catalogo")
def catalog(db: Session = Depends(get_db), user: dict = Depends(staff)):
    out = []
    for code in PRODUCT_CODES:
        p = _params(db, code)
        entry = {
            "producto": code, "nombre_es": p["nombre_es"], "nombre_en": p["nombre_en"],
            "peso_unidad_g": p["peso_unidad_g"], "minimo_maquila_kg": p["minimo_maquila_kg"],
            "materia_prima_nombre": p["materia_prima_nombre"],
            "precio_mp_hoy": _today_mp_price(db, p["materia_prima"]) is not None,
        }
        if code == "chocolate":
            entry["porcentaje_cacao"] = p["porcentaje_cacao"]
        if code == "cafe_tostado":
            entry["pesos_disponibles_g"] = sorted(int(k) for k in p["empaque_por_peso_g"])
        out.append(entry)
    return {"productos": out, "tipo_cambio_hoy": _today_fx(db)}


@router.get("/api/cotizador/parametros")
def get_params(db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    out = {}
    for code in PRODUCT_CODES:
        row = db.get(models.ParametroCosteo, code)
        out[code] = {
            "valores": _params(db, code),
            "por_defecto": DEFAULT_PARAMS[code],
            "personalizado": row is not None,
            "actualizado_por": row.actualizado_por if row else None,
            "actualizado_at": row.actualizado_at if row else None,
        }
    return out


@router.put("/api/cotizador/parametros/{producto}")
def put_params(producto: Literal["cafe_tostado", "pasta_cacao", "chocolate"], data: dict,
               db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    defaults = DEFAULT_PARAMS[producto]
    clean = {}
    for k, v in data.items():
        if k not in defaults or k in ("nombre_es", "nombre_en", "materia_prima", "materia_prima_nombre"):
            continue
        if isinstance(defaults[k], dict):
            if not isinstance(v, dict) or not all(isinstance(x, (int, float)) and x >= 0 for x in v.values()):
                raise HTTPException(status_code=422, detail=f"Valor inválido para {k}.")
            clean[k] = {str(kk): float(vv) for kk, vv in v.items()}
        else:
            if not isinstance(v, (int, float)) or v < 0:
                raise HTTPException(status_code=422, detail=f"Valor inválido para {k}.")
            if k.startswith("rendimiento") and not 0 < v <= 1:
                raise HTTPException(status_code=422, detail=f"{k} debe estar entre 0 y 1.")
            if k == "margen_pct" and v >= 95:
                raise HTTPException(status_code=422, detail="El margen debe ser menor a 95 %.")
            clean[k] = float(v)

    row = db.get(models.ParametroCosteo, producto)
    before = dict(row.data) if row else {}
    if row is None:
        row = models.ParametroCosteo(producto=producto, data={})
        db.add(row)
    row.data = {**before, **clean}
    row.actualizado_por = admin["email"]
    row.actualizado_at = utcnow()
    changed = {k: [before.get(k, defaults[k]), v] for k, v in clean.items() if before.get(k, defaults[k]) != v}
    if changed:
        log_action(db, admin["email"], "costeo.update", "parametros_costeo", producto, changed)
    db.commit()
    return {"producto": producto, "valores": _params(db, producto)}


@router.post("/api/cotizador/calcular")
def calculate(item: QuoteItemIn, db: Session = Depends(get_db), user: dict = Depends(staff)):
    is_admin = user["role"] == roles.ADMIN
    out = _build_item(db, item, allow_cost_edits=is_admin)
    return out if is_admin else _strip_costs(out)


# ------------------------------------------------------------------------------
# Cotizaciones
# ------------------------------------------------------------------------------

@router.get("/api/cotizaciones")
def list_quotes(db: Session = Depends(get_db), user: dict = Depends(staff)):
    q = db.query(models.Cotizacion)
    if user["role"] != roles.ADMIN:
        q = q.filter(models.Cotizacion.creado_por == user["email"])
    rows = q.order_by(models.Cotizacion.id.desc()).limit(200).all()
    return [
        {"id": r.id, "numero": r.numero, "fecha": r.fecha.isoformat(), "estado": r.estado,
         "cliente_nombre": r.cliente_nombre, "cliente_empresa": r.cliente_empresa,
         "moneda": r.moneda, "total_moneda": r.total_moneda, "creado_por": r.creado_por,
         "items": len(r.items)}
        for r in rows
    ]


def _get_visible(db: Session, quote_id: int, user: dict) -> models.Cotizacion:
    q = db.get(models.Cotizacion, quote_id)
    if q is None or (user["role"] != roles.ADMIN and q.creado_por != user["email"]):
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")
    return q


@router.get("/api/cotizaciones/{quote_id}")
def get_quote(quote_id: int, db: Session = Depends(get_db), user: dict = Depends(staff)):
    return _quote_out(_get_visible(db, quote_id, user), user["role"])


@router.post("/api/cotizaciones")
def create_quote(data: QuoteIn, db: Session = Depends(get_db), user: dict = Depends(staff)):
    is_admin = user["role"] == roles.ADMIN
    items = [_build_item(db, it, allow_cost_edits=is_admin) for it in data.items]
    fx = data.tipo_cambio or _today_fx(db)
    total_pen, total_moneda = _totals(items, data.moneda, fx)
    fecha = today_lima()
    now = utcnow()
    q = models.Cotizacion(
        numero=_next_number(db, fecha), fecha=fecha,
        estado=data.estado if is_admin else "borrador",
        cliente_nombre=data.cliente_nombre.strip(), cliente_empresa=data.cliente_empresa,
        cliente_email=data.cliente_email, cliente_pais=data.cliente_pais, cliente_doc=data.cliente_doc,
        moneda=data.moneda, tipo_cambio=fx if data.moneda == "USD" else data.tipo_cambio,
        validez_dias=data.validez_dias, condiciones=data.condiciones,
        notas_internas=data.notas_internas if is_admin else None,
        items=items, total_pen=total_pen, total_moneda=total_moneda,
        origen=data.origen, texto_origen=data.texto_origen,
        creado_por=user["email"], created_at=now,
    )
    db.add(q)
    db.flush()
    log_action(db, user["email"], "cotizacion.create", "cotizacion", q.numero,
               {"cliente": q.cliente_nombre, "moneda": q.moneda, "total": q.total_moneda, "origen": q.origen})
    db.commit()
    return _quote_out(q, user["role"])


@router.put("/api/cotizaciones/{quote_id}")
def update_quote(quote_id: int, data: QuoteIn, db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    q = _get_visible(db, quote_id, admin)
    items = [_build_item(db, it, allow_cost_edits=True) for it in data.items]
    fx = data.tipo_cambio or q.tipo_cambio or _today_fx(db)
    total_pen, total_moneda = _totals(items, data.moneda, fx)
    before = {"estado": q.estado, "total": q.total_moneda, "moneda": q.moneda}
    q.estado = data.estado
    q.cliente_nombre = data.cliente_nombre.strip()
    q.cliente_empresa = data.cliente_empresa
    q.cliente_email = data.cliente_email
    q.cliente_pais = data.cliente_pais
    q.cliente_doc = data.cliente_doc
    q.moneda = data.moneda
    q.tipo_cambio = fx if data.moneda == "USD" else data.tipo_cambio
    q.validez_dias = data.validez_dias
    q.condiciones = data.condiciones
    q.notas_internas = data.notas_internas
    q.items = items
    q.total_pen = total_pen
    q.total_moneda = total_moneda
    q.actualizado_por = admin["email"]
    q.updated_at = utcnow()
    log_action(db, admin["email"], "cotizacion.update", "cotizacion", q.numero,
               {"antes": before, "despues": {"estado": q.estado, "total": q.total_moneda, "moneda": q.moneda}})
    db.commit()
    return _quote_out(q, roles.ADMIN)


@router.delete("/api/cotizaciones/{quote_id}")
def delete_quote(quote_id: int, db: Session = Depends(get_db), admin: dict = Depends(admin_only)):
    q = _get_visible(db, quote_id, admin)
    log_action(db, admin["email"], "cotizacion.delete", "cotizacion", q.numero,
               {"cliente": q.cliente_nombre, "total": q.total_moneda, "moneda": q.moneda})
    db.delete(q)
    db.commit()
    return {"status": "ok"}


# ------------------------------------------------------------------------------
# PDF y envío por correo
# ------------------------------------------------------------------------------

class SendIn(BaseModel):
    para: List[EmailStr] = Field(min_length=1, max_length=5)
    cc: List[EmailStr] = Field(default_factory=list, max_length=5)
    mensaje: str = Field(default="", max_length=4000)
    idioma: Literal["es", "en"] = "es"


def _default_lang(q: models.Cotizacion) -> str:
    return "en" if q.moneda == "USD" else "es"


@router.get("/api/cotizaciones/{quote_id}/pdf")
def quote_pdf(quote_id: int, idioma: Optional[Literal["es", "en"]] = None,
              db: Session = Depends(get_db), user: dict = Depends(staff)):
    q = _get_visible(db, quote_id, user)
    pdf = build_quote_pdf(q, idioma or _default_lang(q))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{q.numero}.pdf"', "Cache-Control": "no-store"},
    )


@router.post("/api/cotizaciones/{quote_id}/enviar")
def send_quote(quote_id: int, data: SendIn, db: Session = Depends(get_db), user: dict = Depends(staff)):
    """Envía el PDF al cliente, siempre con copia al correo del admin."""
    q = _get_visible(db, quote_id, user)
    to = [e.lower() for e in data.para]
    cc = []
    for e in [*settings.admin_notify_list, user["email"], *[x.lower() for x in data.cc]]:
        if e and e not in to and e not in cc:
            cc.append(e)
    reply_to = settings.admin_notify_list[0] if settings.admin_notify_list else user["email"]

    pdf = build_quote_pdf(q, data.idioma)
    payload = build_quote_email(q, pdf, to, cc, data.idioma, data.mensaje, user["name"], reply_to)
    ok, detail = send_email_result(payload, f"cotización {q.numero}")
    if not ok:
        raise HTTPException(status_code=502, detail=detail)

    q.enviado_at = utcnow()
    q.enviado_a = ", ".join(to)
    q.enviado_por = user["email"]
    if q.estado == "borrador":
        q.estado = "enviada"
    log_action(db, user["email"], "cotizacion.send", "cotizacion", q.numero,
               {"para": to, "cc": cc, "idioma": data.idioma, "total": q.total_moneda, "moneda": q.moneda})
    db.commit()
    return {"status": "ok", "para": to, "cc": cc, "estado": q.estado, "enviado_at": q.enviado_at}
