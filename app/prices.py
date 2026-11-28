"""Precio del día (etapa 2).

- El admin, cada mañana, confirma la cotización de bolsa y el tipo de cambio,
  ingresa el precio en zona y (opcional) la venta de referencia del exportador.
  El sistema calcula el máximo de compra y el margen proyectado.
- El colaborador ve SOLO el precio máximo de compra publicado HOY. Si hoy aún no
  se publicó, no ve nada (nunca el precio de ayer: regla dura de CLAUDE.md).
- Fechas en America/Lima.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models, roles
from app.audit import log_action
from app.auth import check_role
from app.database import get_db
from app.pricing import ALARM_PCT, BREAKEVEN_PCT, PRODUCTS, compute, margin_at, today_lima
from app.timeutil import utcnow

router = APIRouter()

ProductCode = Literal["cafe_pergamino", "cacao_conv", "cacao_fino"]


class PriceInput(BaseModel):
    cotizacion_intl: Optional[float] = Field(default=None, gt=0, lt=100000)
    tipo_cambio: float = Field(gt=2, lt=6)
    precio_zona_skg: Optional[float] = Field(default=None, gt=0, lt=200)
    venta_ref_skg: Optional[float] = Field(default=None, gt=0, lt=200)
    margen_objetivo_skg: Optional[float] = Field(default=None, ge=0, lt=20)
    # Si se omite, se publica el máximo calculado.
    compra_publicada_skg: Optional[float] = Field(default=None, gt=0, lt=200)


class CalcInput(BaseModel):
    producto: ProductCode
    precio_skg: float = Field(gt=0, lt=200)
    kg: Optional[float] = Field(default=None, gt=0, lt=1_000_000)


def _row_today(db: Session, product: str) -> Optional[models.PrecioDiario]:
    return (
        db.query(models.PrecioDiario)
        .filter(models.PrecioDiario.fecha == today_lima(), models.PrecioDiario.producto == product)
        .order_by(models.PrecioDiario.id.desc())
        .first()
    )


def _last_row(db: Session, product: str) -> Optional[models.PrecioDiario]:
    return (
        db.query(models.PrecioDiario)
        .filter(models.PrecioDiario.producto == product, models.PrecioDiario.fecha < today_lima())
        .order_by(models.PrecioDiario.fecha.desc(), models.PrecioDiario.id.desc())
        .first()
    )


def _calc_from_row(row: models.PrecioDiario) -> dict:
    return compute(
        row.producto, row.cotizacion_intl, row.tipo_cambio,
        row.precio_zona_skg, row.venta_ref_skg, row.margen_objetivo_skg,
    )


def _rule_info(code: str) -> dict:
    r = PRODUCTS[code]
    return {
        "producto": code,
        "nombre_es": r.name_es,
        "nombre_en": r.name_en,
        "unidad_intl": r.unit_intl,
        "costos_skg": r.costs_skg,
        "margen_objetivo_default": r.default_margin_skg,
    }


@router.get("/api/precios/hoy")
def get_today(
    db: Session = Depends(get_db),
    user: dict = Depends(check_role([roles.ADMIN, roles.COLABORADOR])),
):
    fecha = today_lima()
    items = []
    for code in PRODUCTS:
        row = _row_today(db, code)
        publicado = row is not None and row.compra_publicada_skg is not None

        if user["role"] == roles.COLABORADOR:
            items.append({
                "producto": code,
                "nombre_es": PRODUCTS[code].name_es,
                "nombre_en": PRODUCTS[code].name_en,
                "publicado": publicado,
                "compra_max_skg": row.compra_publicada_skg if publicado else None,
                "actualizado_at": row.actualizado_at if publicado else None,
            })
            continue

        last = _last_row(db, code)
        items.append({
            **_rule_info(code),
            "publicado": publicado,
            "compra_publicada_skg": row.compra_publicada_skg if row else None,
            "entrada": None if row is None else {
                "cotizacion_intl": row.cotizacion_intl,
                "tipo_cambio": row.tipo_cambio,
                "precio_zona_skg": row.precio_zona_skg,
                "venta_ref_skg": row.venta_ref_skg,
                "margen_objetivo_skg": row.margen_objetivo_skg,
            },
            "calculo": _calc_from_row(row) if row else None,
            "actualizado_por": row.actualizado_por if row else None,
            "actualizado_at": row.actualizado_at if row else None,
            # Solo sugerencia para prellenar el formulario: nunca se usa para calcular.
            "anterior": None if last is None else {
                "fecha": last.fecha.isoformat(),
                "cotizacion_intl": last.cotizacion_intl,
                "tipo_cambio": last.tipo_cambio,
                "precio_zona_skg": last.precio_zona_skg,
                "venta_ref_skg": last.venta_ref_skg,
                "margen_objetivo_skg": last.margen_objetivo_skg,
                "compra_publicada_skg": last.compra_publicada_skg,
            },
        })

    out = {"fecha": fecha.isoformat(), "productos": items}
    if user["role"] == roles.ADMIN:
        out["umbrales"] = {"equilibrio_pct": BREAKEVEN_PCT, "alarma_pct": ALARM_PCT}
    return out


@router.post("/api/precios/preview/{producto}")
def preview(producto: ProductCode, data: PriceInput, user: dict = Depends(check_role([roles.ADMIN]))):
    """Calcula sin guardar (para ver el resultado mientras se llena el formulario)."""
    return compute(producto, data.cotizacion_intl, data.tipo_cambio,
                   data.precio_zona_skg, data.venta_ref_skg, data.margen_objetivo_skg)


@router.put("/api/precios/hoy/{producto}")
def publish_today(
    producto: ProductCode,
    data: PriceInput,
    db: Session = Depends(get_db),
    admin: dict = Depends(check_role([roles.ADMIN])),
):
    rule = PRODUCTS[producto]
    if rule.unit_intl and data.cotizacion_intl is None:
        raise HTTPException(status_code=422, detail=f"Falta la cotización de bolsa ({rule.unit_intl}).")
    if rule.unit_intl is None and data.venta_ref_skg is None:
        raise HTTPException(status_code=422, detail="El cacao fino se calcula sobre la venta de referencia del comprador: ingrésala.")

    calc = compute(producto, data.cotizacion_intl, data.tipo_cambio,
                   data.precio_zona_skg, data.venta_ref_skg, data.margen_objetivo_skg)
    if calc["compra_max_skg"] is None or calc["compra_max_skg"] <= 0:
        raise HTTPException(status_code=422, detail="Con estos datos el máximo de compra no es positivo. Revisa los valores.")

    published = data.compra_publicada_skg if data.compra_publicada_skg is not None else calc["compra_max_skg"]
    row = _row_today(db, producto)
    before = None
    if row is None:
        row = models.PrecioDiario(fecha=today_lima(), producto=producto, fuente="manual")
        db.add(row)
    else:
        before = {"compra_publicada_skg": row.compra_publicada_skg, "precio_zona_skg": row.precio_zona_skg}

    row.cotizacion_intl = data.cotizacion_intl if rule.unit_intl else None
    row.tipo_cambio = data.tipo_cambio
    row.paridad_skg = calc["paridad_skg"]
    row.compra_max_skg = calc["compra_max_skg"]
    row.compra_publicada_skg = round(published, 2)
    row.venta_ref_skg = data.venta_ref_skg
    row.precio_zona_skg = data.precio_zona_skg
    row.margen_objetivo_skg = calc["margen_objetivo_skg"]
    row.actualizado_por = admin["email"]
    row.actualizado_at = utcnow()
    row.fuente = "manual"
    db.flush()

    log_action(db, admin["email"], "precio.publish", "precio_diario", row.id, {
        "producto": producto,
        "fecha": row.fecha.isoformat(),
        "compra_publicada_skg": row.compra_publicada_skg,
        "compra_max_skg": row.compra_max_skg,
        "precio_zona_skg": row.precio_zona_skg,
        **({"antes": before} if before else {}),
    })
    db.commit()
    return {"producto": producto, "compra_publicada_skg": row.compra_publicada_skg, "calculo": calc}


@router.post("/api/precios/calcular")
def calculate(data: CalcInput, db: Session = Depends(get_db), admin: dict = Depends(check_role([roles.ADMIN]))):
    """Margen proyectado de una compra a `precio_skg` con el precio del día de HOY."""
    row = _row_today(db, data.producto)
    if row is None:
        raise HTTPException(status_code=409, detail="Primero publica el precio de hoy para este producto.")
    calc = _calc_from_row(row)
    return {
        "producto": data.producto,
        "precio_skg": data.precio_skg,
        "compra_max_skg": calc["compra_max_skg"],
        "sobre_maximo": data.precio_skg > (calc["compra_max_skg"] or 0),
        "margen": margin_at(calc["base_venta_skg"], PRODUCTS[data.producto].costs_skg, data.precio_skg, data.kg),
    }
