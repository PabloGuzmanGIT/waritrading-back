"""Catálogo de productos: API pública (sitio) + CMS del portal (solo admin).

- Línea `retail` (/tienda): presentaciones con precio en S/; el pedido se hace por
  WhatsApp desde el sitio (sin carrito ni pasarela).
- Línea `corporativo` (/products): sin precio público; MOQ + cotización.
  Regla: el precio de un producto corporativo NUNCA sale por la API pública, aunque
  alguien lo haya cargado (además se borra al guardar).
- Solo los productos `publicado` aparecen en la API pública. "Eliminar" archiva.
"""
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app import models, roles
from app.audit import log_action
from app.auth import check_role
from app.database import get_db
from app.timeutil import utcnow

router = APIRouter()
admin_only = check_role([roles.ADMIN])

Linea = Literal["retail", "corporativo"]
Categoria = Literal["cafe", "cacao", "chocolate", "derivado", "maquila", "private_label"]
Estado = Literal["borrador", "publicado", "archivado"]
Molienda = Literal["grano", "molido", "na"]
LOCALES = ("es", "en", "ja")


# ------------------------------------------------------------------------------
# Esquemas
# ------------------------------------------------------------------------------

class Oferta(BaseModel):
    t: str = Field(min_length=1, max_length=120)
    d: str = Field(default="", max_length=600)
    moq: Optional[str] = Field(default=None, max_length=60)
    propio: Optional[bool] = None


class ProductoTexto(BaseModel):
    nombre: str = Field(min_length=2, max_length=140)
    eyebrow: str = Field(default="", max_length=60)
    resumen: str = Field(default="", max_length=600)
    descripcion: str = Field(default="", max_length=4000)
    notas: List[str] = Field(default_factory=list, max_length=12)
    ofertas: List[Oferta] = Field(default_factory=list, max_length=12)
    specs: List[List[str]] = Field(default_factory=list, max_length=24)

    @field_validator("notas")
    @classmethod
    def _notas(cls, v: List[str]) -> List[str]:
        return [s.strip()[:80] for s in v if s.strip()]

    @field_validator("specs")
    @classmethod
    def _specs(cls, v: List[List[str]]) -> List[List[str]]:
        out = []
        for row in v:
            if len(row) != 2:
                raise ValueError("Cada fila de la ficha debe tener etiqueta y valor.")
            label, value = row[0].strip()[:80], row[1].strip()[:300]
            if label or value:
                out.append([label, value])
        return out


class ProductoContenido(BaseModel):
    es: ProductoTexto
    en: ProductoTexto
    ja: Optional[ProductoTexto] = None


class Imagen(BaseModel):
    url: str = Field(pattern=r"^(https://|/)", max_length=600)
    public_id: Optional[str] = Field(default=None, max_length=200)
    alt: Dict[str, str] = Field(default_factory=dict)


class PresentacionIn(BaseModel):
    etiqueta: str = Field(min_length=1, max_length=60)
    peso_g: Optional[int] = Field(default=None, gt=0, le=100000)
    molienda: Molienda = "na"
    precio_pen: Optional[float] = Field(default=None, gt=0, le=100000)
    sku: Optional[str] = Field(default=None, max_length=40)
    disponible: bool = True


class ProductoIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=60)
    linea: Linea
    categoria: Categoria
    estado: Estado = "borrador"
    destacado: bool = False
    orden: int = Field(default=0, ge=0, le=10000)
    origen: Optional[str] = Field(default=None, max_length=120)
    moq_kg: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    propio: bool = True
    cotizador_codigo: Optional[str] = Field(default=None, max_length=40)
    contenido: ProductoContenido
    imagenes: List[Imagen] = Field(default_factory=list, max_length=12)
    presentaciones: List[PresentacionIn] = Field(default_factory=list, max_length=20)


class EstadoIn(BaseModel):
    estado: Estado


class OrdenIn(BaseModel):
    ids: List[int] = Field(min_length=1, max_length=500)


# ------------------------------------------------------------------------------
# Serialización
# ------------------------------------------------------------------------------

def _texto(p: models.Producto, locale: str) -> dict:
    """Texto en el idioma pedido; ja cae a en, y todo cae a es."""
    c = p.contenido or {}
    chain = {"ja": ("ja", "en", "es"), "en": ("en", "es"), "es": ("es", "en")}.get(locale, ("es", "en"))
    for loc in chain:
        if c.get(loc):
            return c[loc]
    return {}


def _alt(img: dict, locale: str) -> str:
    alt = img.get("alt") or {}
    return alt.get(locale) or alt.get("en") or alt.get("es") or ""


def _presentacion(pr: models.PresentacionProducto, con_precio: bool) -> dict:
    return {
        "id": pr.id,
        "etiqueta": pr.etiqueta,
        "peso_g": pr.peso_g,
        "molienda": pr.molienda,
        "precio_pen": pr.precio_pen if con_precio else None,
        "sku": pr.sku,
        "disponible": pr.disponible,
    }


def _publico(p: models.Producto, locale: str, full: bool) -> dict:
    t = _texto(p, locale)
    retail = p.linea == "retail"
    pres = [_presentacion(pr, con_precio=retail) for pr in p.presentaciones]
    precios = [x["precio_pen"] for x in pres if x["disponible"] and x["precio_pen"]]
    imgs = [{"url": i.get("url"), "alt": _alt(i, locale)} for i in (p.imagenes or []) if i.get("url")]
    data = {
        "slug": p.slug,
        "linea": p.linea,
        "categoria": p.categoria,
        "destacado": p.destacado,
        "origen": p.origen,
        "moq_kg": p.moq_kg,
        "propio": p.propio,
        "cotizador_codigo": p.cotizador_codigo,
        "nombre": t.get("nombre", p.slug),
        "eyebrow": t.get("eyebrow", ""),
        "resumen": t.get("resumen", ""),
        "notas": t.get("notas", []),
        "portada": imgs[0] if imgs else None,
        "precio_desde_pen": min(precios) if retail and precios else None,
        "presentaciones": pres,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }
    if full:
        data.update({
            "descripcion": t.get("descripcion", ""),
            "ofertas": t.get("ofertas", []),
            "specs": t.get("specs", []),
            "imagenes": imgs,
        })
    return data


def _admin(p: models.Producto) -> dict:
    return {
        "id": p.id,
        "slug": p.slug,
        "linea": p.linea,
        "categoria": p.categoria,
        "estado": p.estado,
        "destacado": p.destacado,
        "orden": p.orden,
        "origen": p.origen,
        "moq_kg": p.moq_kg,
        "propio": p.propio,
        "cotizador_codigo": p.cotizador_codigo,
        "contenido": p.contenido,
        "imagenes": p.imagenes or [],
        "presentaciones": [
            {**_presentacion(pr, con_precio=True), "orden": pr.orden} for pr in p.presentaciones
        ],
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "actualizado_por": p.actualizado_por,
    }


# ------------------------------------------------------------------------------
# Validación y escritura
# ------------------------------------------------------------------------------

def _validar(data: ProductoIn) -> None:
    if data.linea == "retail" and data.estado == "publicado":
        if not any(pr.precio_pen and pr.disponible for pr in data.presentaciones):
            raise HTTPException(
                status_code=422,
                detail="Para publicar un producto de tienda carga al menos una presentación disponible con precio.",
            )


def _aplicar(p: models.Producto, data: ProductoIn, actor: str) -> None:
    retail = data.linea == "retail"
    for field in ("slug", "linea", "categoria", "estado", "destacado", "orden", "propio"):
        setattr(p, field, getattr(data, field))
    p.origen = (data.origen or "").strip() or None
    p.moq_kg = None if retail else data.moq_kg
    p.cotizador_codigo = (data.cotizador_codigo or "").strip() or None
    p.contenido = data.contenido.model_dump(exclude_none=True)
    p.imagenes = [i.model_dump(exclude_none=True) for i in data.imagenes]
    p.presentaciones = [
        models.PresentacionProducto(
            etiqueta=pr.etiqueta.strip(),
            peso_g=pr.peso_g,
            molienda=pr.molienda,
            # El precio B2B no se guarda: se cotiza según el día y el volumen.
            precio_pen=pr.precio_pen if retail else None,
            sku=(pr.sku or "").strip() or None,
            disponible=pr.disponible,
            orden=i,
        )
        for i, pr in enumerate(data.presentaciones)
    ]
    p.updated_at = utcnow()
    p.actualizado_por = actor


def _get(db: Session, producto_id: int) -> models.Producto:
    p = db.get(models.Producto, producto_id)
    if not p:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return p


def _slug_libre(db: Session, slug: str, excepto: Optional[int] = None) -> None:
    q = db.query(models.Producto).filter(models.Producto.slug == slug)
    if excepto:
        q = q.filter(models.Producto.id != excepto)
    if q.first():
        raise HTTPException(status_code=409, detail="Ya existe un producto con ese slug.")


# ------------------------------------------------------------------------------
# Público
# ------------------------------------------------------------------------------

@router.get("/api/catalogo")
def list_catalogo(linea: Optional[Linea] = None, destacado: Optional[bool] = None,
                  locale: str = "es", db: Session = Depends(get_db)):
    q = db.query(models.Producto).filter(models.Producto.estado == "publicado")
    if linea:
        q = q.filter(models.Producto.linea == linea)
    if destacado is not None:
        q = q.filter(models.Producto.destacado == destacado)
    rows = q.order_by(models.Producto.orden, models.Producto.id).all()
    return [_publico(p, locale, full=False) for p in rows]


@router.get("/api/catalogo/{slug}")
def get_catalogo(slug: str, locale: str = "es", db: Session = Depends(get_db)):
    p = (
        db.query(models.Producto)
        .filter(models.Producto.slug == slug, models.Producto.estado == "publicado")
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return _publico(p, locale, full=True)


# ------------------------------------------------------------------------------
# Admin (CMS)
# ------------------------------------------------------------------------------

@router.get("/api/admin/productos")
def admin_list(db: Session = Depends(get_db), user: dict = Depends(admin_only)):
    rows = db.query(models.Producto).order_by(models.Producto.linea, models.Producto.orden, models.Producto.id).all()
    return [_admin(p) for p in rows]


@router.get("/api/admin/productos/{producto_id}")
def admin_get(producto_id: int, db: Session = Depends(get_db), user: dict = Depends(admin_only)):
    return _admin(_get(db, producto_id))


@router.post("/api/admin/productos")
def admin_create(data: ProductoIn, db: Session = Depends(get_db), user: dict = Depends(admin_only)):
    _validar(data)
    _slug_libre(db, data.slug)
    p = models.Producto()
    _aplicar(p, data, user["email"])
    db.add(p)
    db.flush()
    log_action(db, user["email"], "producto.create", "producto", p.id, {"slug": p.slug, "linea": p.linea})
    db.commit()
    db.refresh(p)
    return _admin(p)


@router.put("/api/admin/productos/{producto_id}")
def admin_update(producto_id: int, data: ProductoIn, db: Session = Depends(get_db),
                 user: dict = Depends(admin_only)):
    p = _get(db, producto_id)
    _validar(data)
    _slug_libre(db, data.slug, excepto=p.id)
    antes = {"slug": p.slug, "estado": p.estado}
    _aplicar(p, data, user["email"])
    log_action(db, user["email"], "producto.update", "producto", p.id,
               {"antes": antes, "slug": p.slug, "estado": p.estado})
    db.commit()
    db.refresh(p)
    return _admin(p)


@router.patch("/api/admin/productos/{producto_id}/estado")
def admin_estado(producto_id: int, data: EstadoIn, db: Session = Depends(get_db),
                 user: dict = Depends(admin_only)):
    p = _get(db, producto_id)
    if data.estado == "publicado" and p.linea == "retail":
        if not any(pr.precio_pen and pr.disponible for pr in p.presentaciones):
            raise HTTPException(
                status_code=422,
                detail="Para publicar un producto de tienda carga al menos una presentación disponible con precio.",
            )
    antes = p.estado
    p.estado = data.estado
    p.updated_at = utcnow()
    p.actualizado_por = user["email"]
    log_action(db, user["email"], "producto.estado", "producto", p.id, {"antes": antes, "despues": p.estado})
    db.commit()
    db.refresh(p)
    return _admin(p)


@router.delete("/api/admin/productos/{producto_id}")
def admin_archive(producto_id: int, db: Session = Depends(get_db), user: dict = Depends(admin_only)):
    p = _get(db, producto_id)
    p.estado = "archivado"
    p.destacado = False
    p.updated_at = utcnow()
    p.actualizado_por = user["email"]
    log_action(db, user["email"], "producto.archive", "producto", p.id, {"slug": p.slug})
    db.commit()
    return {"status": "archivado"}


@router.put("/api/admin/productos-orden")
def admin_orden(data: OrdenIn, db: Session = Depends(get_db), user: dict = Depends(admin_only)):
    rows = {p.id: p for p in db.query(models.Producto).filter(models.Producto.id.in_(data.ids)).all()}
    if len(rows) != len(set(data.ids)):
        raise HTTPException(status_code=404, detail="Algún producto no existe.")
    for i, pid in enumerate(data.ids):
        rows[pid].orden = i
    log_action(db, user["email"], "producto.orden", "producto", None, {"ids": data.ids})
    db.commit()
    return {"status": "ok"}
