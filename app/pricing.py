"""Precio del día y calculadora de compra (fuente de verdad: CLAUDE.md).

Café, máx. compra S//kg pergamino = (¢/lb × 2.2046 × TC ÷ 100) × 0.73 − 1.15 − margen (típ. 0.75)
Cacao, máx. compra S//kg seco     = (US$/t ÷ 1000 × TC) × 0.90 − 0.95 − margen (típ. 0.90)

"Paridad" es el primer término (valor de venta teórico del kg puesto en Ayacucho).
El cacao fino de aroma no tiene fórmula de bolsa: se calcula sobre el precio que
cotiza el comprador (venta de referencia).

Base de venta = la MENOR entre paridad y venta de referencia (si hay ambas): si el
exportador paga menos que la paridad, el máximo de compra se calcula sobre lo que
realmente se va a cobrar.

Margen proyectado comprando a P S//kg:
    S//kg = base_venta − costos − P
    %     = S//kg ÷ (P + costos)        (sobre el capital que se inmoviliza por kg)
Punto de equilibrio del negocio: 3.28 % por ciclo; alarma ≤ 2.5 %.
"""
import datetime
from dataclasses import dataclass
from typing import Optional
from zoneinfo import ZoneInfo

LIMA = ZoneInfo("America/Lima")

BREAKEVEN_PCT = 3.28
ALARM_PCT = 2.5
KG_PER_LB = 2.2046


@dataclass(frozen=True)
class ProductRule:
    code: str
    name_es: str
    name_en: str
    unit_intl: Optional[str]   # None = sin cotización de bolsa (fino)
    yield_factor: float        # rendimiento (café pergamino→oro 0.73; cacao 0.90)
    costs_skg: float           # costos por kg
    default_margin_skg: float  # margen objetivo típico


PRODUCTS: dict[str, ProductRule] = {
    "cafe_pergamino": ProductRule("cafe_pergamino", "Café pergamino", "Parchment coffee", "¢/lb", 0.73, 1.15, 0.75),
    "cacao_conv": ProductRule("cacao_conv", "Cacao convencional (seco)", "Conventional cocoa (dry)", "US$/t", 0.90, 0.95, 0.90),
    "cacao_fino": ProductRule("cacao_fino", "Cacao fino de aroma (seco)", "Fine-flavor cocoa (dry)", None, 0.90, 0.95, 0.90),
}


def today_lima() -> datetime.date:
    return datetime.datetime.now(LIMA).date()


def parity_skg(product: str, intl: Optional[float], fx: Optional[float]) -> Optional[float]:
    """Valor teórico S//kg a partir de la bolsa. None si no aplica o faltan datos."""
    rule = PRODUCTS[product]
    if rule.unit_intl is None or not intl or not fx:
        return None
    if product == "cafe_pergamino":
        return intl * KG_PER_LB * fx / 100 * rule.yield_factor
    return intl / 1000 * fx * rule.yield_factor


def _r(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x, 2)


def compute(
    product: str,
    intl: Optional[float],
    fx: Optional[float],
    zone_price_skg: Optional[float] = None,
    sale_ref_skg: Optional[float] = None,
    margin_skg: Optional[float] = None,
) -> dict:
    """Cálculo completo de un producto. Todo en S//kg salvo los %."""
    rule = PRODUCTS[product]
    margin = rule.default_margin_skg if margin_skg is None else margin_skg
    parity = parity_skg(product, intl, fx)

    candidates = [v for v in (parity, sale_ref_skg) if v]
    sale_base = min(candidates) if candidates else None
    max_buy = sale_base - rule.costs_skg - margin if sale_base is not None else None

    result = {
        "producto": product,
        "paridad_skg": _r(parity),
        "venta_ref_skg": _r(sale_ref_skg),
        "base_venta_skg": _r(sale_base),
        "base_venta_origen": (
            None if sale_base is None
            else "venta_ref" if sale_ref_skg is not None and sale_base == sale_ref_skg
            else "paridad"
        ),
        "costos_skg": rule.costs_skg,
        "margen_objetivo_skg": margin,
        "compra_max_skg": _r(max_buy),
        "precio_zona_skg": _r(zone_price_skg),
        "margen_zona": margin_at(sale_base, rule.costs_skg, zone_price_skg),
        "zona_sobre_maximo": bool(zone_price_skg and max_buy is not None and zone_price_skg > max_buy),
    }
    return result


def margin_at(sale_base: Optional[float], costs: float, price: Optional[float], kg: Optional[float] = None) -> Optional[dict]:
    """Margen proyectado comprando a `price` S//kg (opcionalmente para `kg`)."""
    if sale_base is None or not price:
        return None
    per_kg = sale_base - costs - price
    pct = per_kg / (price + costs) * 100
    out = {
        "skg": round(per_kg, 2),
        "pct": round(pct, 2),
        "estado": "ok" if pct >= BREAKEVEN_PCT else "bajo" if pct > ALARM_PCT else "alarma",
    }
    if kg:
        out["kg"] = kg
        out["total_s"] = round(per_kg * kg, 2)
        out["capital_s"] = round((price + costs) * kg, 2)
    return out
