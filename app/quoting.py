"""Motor de costeo del cotizador de producto final y maquila.

Cada producto tiene parámetros (rendimientos, costos de proceso, empaque, margen)
que el admin puede editar desde el portal (tabla parametros_costeo). Los valores
por defecto de DEFAULT_PARAMS son SUPUESTOS INICIALES: hay que reemplazarlos con
los costos reales de la planta y de las plantas aliadas.

Modalidades:
- producto_final: Wari pone la materia prima (precio del día) y entrega el producto.
- maquila: el cliente entrega la materia prima; se cobra solo el servicio.

Precio de venta = costo ÷ (1 − margen%)   (margen sobre el precio de venta)

Todas las cifras en S/. La conversión a USD se hace al final, en la cotización.
"""
import copy
from typing import Optional

# ------------------------------------------------------------------------------
# Catálogo y parámetros por defecto (POR CONFIRMAR)
# ------------------------------------------------------------------------------

DEFAULT_PARAMS: dict[str, dict] = {
    "cafe_tostado": {
        "nombre_es": "Café tostado",
        "nombre_en": "Roasted coffee",
        "materia_prima": "cafe_pergamino",       # producto del precio del día
        "materia_prima_nombre": "Café pergamino",
        "rendimiento_pilado": 0.73,               # pergamino → oro (CLAUDE.md)
        "rendimiento_tostado": 0.84,              # merma de tueste ~16 %
        "costo_pilado_kg_mp": 0.40,               # S/ por kg de pergamino (tercero)
        "costo_tostado_kg": 3.00,                 # S/ por kg tostado (gas, energía, mano de obra)
        "costo_molienda_kg": 0.50,                # solo si se pide molido
        "empaque_por_peso_g": {"250": 1.20, "500": 1.50, "1000": 2.00},  # bolsa con válvula
        "etiqueta_unidad": 0.30,
        "peso_unidad_g": 250,
        "margen_pct": 25.0,
        "minimo_maquila_kg": 4,
    },
    "pasta_cacao": {
        "nombre_es": "Pasta de cacao (licor 100 %) en tabletas",
        "nombre_en": "Cocoa mass (100 % liquor) tablets",
        "materia_prima": "cacao_conv",
        "materia_prima_nombre": "Cacao seco",
        "rendimiento_descascarillado": 0.80,      # tostado + descascarillado
        "rendimiento_refinado": 0.98,
        "costo_tostado_descascarillado_kg_mp": 1.50,  # S/ por kg de cacao seco
        "costo_molienda_refinado_kg": 2.50,       # S/ por kg de pasta
        "costo_moldeado_kg": 3.00,                # moldeado de tabletas (planta aliada)
        "empaque_unidad": 0.80,
        "etiqueta_unidad": 0.30,
        "peso_unidad_g": 500,
        "margen_pct": 30.0,
        "minimo_maquila_kg": 25,
    },
    "chocolate": {
        "nombre_es": "Chocolate en tabletas",
        "nombre_en": "Chocolate bars",
        "materia_prima": "cacao_conv",
        "materia_prima_nombre": "Cacao seco",
        "porcentaje_cacao": 70.0,                 # el resto es azúcar
        "rendimiento_descascarillado": 0.80,
        "rendimiento_refinado": 0.98,
        "costo_tostado_descascarillado_kg_mp": 1.50,
        "costo_azucar_kg": 4.50,
        "costo_refinado_conchado_kg": 5.00,       # S/ por kg de chocolate
        "costo_templado_moldeado_kg": 6.00,       # planta aliada
        "empaque_unidad": 1.20,                   # foil + caja
        "etiqueta_unidad": 0.00,                  # incluida en la caja
        "peso_unidad_g": 80,
        "margen_pct": 35.0,
        "minimo_maquila_kg": 25,
    },
}

PRODUCT_CODES = tuple(DEFAULT_PARAMS)


def merged_params(stored: Optional[dict], product: str) -> dict:
    """Parámetros por defecto con lo que el admin haya guardado encima."""
    base = copy.deepcopy(DEFAULT_PARAMS[product])
    if stored:
        base.update({k: v for k, v in stored.items() if k in base})
    return base


# ------------------------------------------------------------------------------
# Cálculo de un ítem
# ------------------------------------------------------------------------------

def _line(key: str, concepto: str, cantidad: float, unidad: str, costo_unitario: float, detalle: str = "") -> dict:
    return {
        "key": key,
        "concepto": concepto,
        "detalle": detalle,
        "cantidad": round(cantidad, 3),
        "unidad": unidad,
        "costo_unitario": round(costo_unitario, 4),
        "monto": round(cantidad * costo_unitario, 2),
    }


def price_from_cost(cost: float, margin_pct: float) -> float:
    margin = min(max(margin_pct, 0.0), 95.0) / 100
    return cost / (1 - margin)


def calculate_item(
    product: str,
    params: dict,
    *,
    modalidad: str = "producto_final",
    kg: Optional[float] = None,
    unidades: Optional[int] = None,
    peso_unidad_g: Optional[float] = None,
    molido: bool = False,
    porcentaje_cacao: Optional[float] = None,
    precio_mp_skg: Optional[float] = None,
    margen_pct: Optional[float] = None,
) -> dict:
    """Ficha de costos sugerida para un ítem. Todas las líneas son editables luego."""
    p = params
    peso_g = float(peso_unidad_g or p["peso_unidad_g"])
    if unidades:
        kg_final = unidades * peso_g / 1000
    else:
        kg_final = float(kg or 0)
        unidades = int(round(kg_final * 1000 / peso_g)) if peso_g else 0
    maquila = modalidad == "maquila"
    avisos: list[str] = []
    lines: list[dict] = []

    if product == "cafe_tostado":
        rend = p["rendimiento_pilado"] * p["rendimiento_tostado"]
        kg_mp = kg_final / rend
        kg_oro = kg_final / p["rendimiento_tostado"]
        if not maquila:
            lines.append(_line("materia_prima", f"{p['materia_prima_nombre']} (materia prima)", kg_mp, "kg", precio_mp_skg or 0,
                               f"{rend:.2f} kg tostado por kg pergamino"))
        lines.append(_line("pilado", "Pilado (pergamino → oro)", kg_mp, "kg", p["costo_pilado_kg_mp"], f"{kg_oro:.1f} kg de café oro"))
        lines.append(_line("tostado", "Tostado", kg_final, "kg", p["costo_tostado_kg"]))
        if molido:
            lines.append(_line("molienda", "Molienda", kg_final, "kg", p["costo_molienda_kg"]))
        bolsas = p["empaque_por_peso_g"]
        costo_bolsa = bolsas.get(str(int(peso_g)))
        if costo_bolsa is None:
            # Peso no estándar: el más cercano por encima, o el mayor.
            sizes = sorted(int(k) for k in bolsas)
            near = next((s for s in sizes if s >= peso_g), sizes[-1])
            costo_bolsa = bolsas[str(near)]
            avisos.append(f"No hay costo de bolsa para {int(peso_g)} g; se usó el de {near} g.")
        lines.append(_line("empaque", f"Bolsa con válvula {int(peso_g)} g", unidades, "u", costo_bolsa))

    elif product in ("pasta_cacao", "chocolate"):
        rend_pasta = p["rendimiento_descascarillado"] * p["rendimiento_refinado"]
        if product == "pasta_cacao":
            kg_pasta = kg_final
        else:
            pct = float(porcentaje_cacao if porcentaje_cacao is not None else p["porcentaje_cacao"])
            if not 30 <= pct <= 100:
                avisos.append(f"Porcentaje de cacao poco usual: {pct:.0f} %.")
            kg_pasta = kg_final * pct / 100
        kg_mp = kg_pasta / rend_pasta
        if not maquila:
            lines.append(_line("materia_prima", f"{p['materia_prima_nombre']} (materia prima)", kg_mp, "kg", precio_mp_skg or 0,
                               f"{rend_pasta:.2f} kg de pasta por kg de cacao"))
        lines.append(_line("tostado_descascarillado", "Tostado y descascarillado", kg_mp, "kg", p["costo_tostado_descascarillado_kg_mp"]))
        if product == "pasta_cacao":
            lines.append(_line("refinado", "Molienda y refinado", kg_final, "kg", p["costo_molienda_refinado_kg"]))
            lines.append(_line("moldeado", "Moldeado de tabletas", kg_final, "kg", p["costo_moldeado_kg"]))
        else:
            kg_azucar = kg_final - kg_pasta
            if kg_azucar > 0:
                lines.append(_line("azucar", "Azúcar", kg_azucar, "kg", p["costo_azucar_kg"]))
            lines.append(_line("refinado", "Refinado y conchado", kg_final, "kg", p["costo_refinado_conchado_kg"]))
            lines.append(_line("moldeado", "Templado y moldeado", kg_final, "kg", p["costo_templado_moldeado_kg"]))
        lines.append(_line("empaque", f"Empaque {int(peso_g)} g", unidades, "u", p["empaque_unidad"]))
    else:
        raise ValueError(f"Producto no soportado: {product}")

    if p.get("etiqueta_unidad"):
        lines.append(_line("etiqueta", "Etiqueta", unidades, "u", p["etiqueta_unidad"]))

    if not maquila and not precio_mp_skg:
        avisos.append("Falta el precio de la materia prima: publica el precio del día o ingrésalo a mano.")
    if maquila and kg_final < p["minimo_maquila_kg"]:
        avisos.append(f"Pedido bajo el mínimo de maquila ({p['minimo_maquila_kg']} kg).")

    out = summarize(lines, margen_pct if margen_pct is not None else p["margen_pct"], kg=kg_final, unidades=unidades)
    out.update({
        "producto": product,
        "modalidad": modalidad,
        "kg": round(kg_final, 3),
        "unidades": unidades,
        "peso_unidad_g": peso_g,
        "molido": molido if product == "cafe_tostado" else None,
        "porcentaje_cacao": (porcentaje_cacao if porcentaje_cacao is not None else p["porcentaje_cacao"]) if product == "chocolate" else None,
        "kg_materia_prima": round(kg_mp, 2),
        "materia_prima_nombre": p["materia_prima_nombre"],
        "precio_mp_skg": precio_mp_skg,
        "avisos": avisos,
    })
    return out


def summarize(lines: list[dict], margen_pct: float, precio_manual: Optional[float] = None, kg: float = 0, unidades: int = 0) -> dict:
    """Totales de un ítem a partir de sus líneas (ya editadas o recién calculadas)."""
    costo = round(sum(float(l.get("monto") or 0) for l in lines), 2)
    if precio_manual is not None and precio_manual > 0:
        precio = precio_manual
        margen = (1 - costo / precio) * 100 if precio else 0
    else:
        margen = margen_pct
        precio = price_from_cost(costo, margen_pct)
    return {
        "lineas": lines,
        "costo_total": costo,
        "margen_pct": round(margen, 2),
        "precio_total": round(precio, 2),
        "utilidad": round(precio - costo, 2),
        **({"precio_kg": round(precio / kg, 2)} if kg else {}),
        **({"precio_unidad": round(precio / unidades, 2)} if unidades else {}),
    }


def default_description(item: dict, lang: str = "es") -> str:
    """Descripción automática de un ítem (la que se usa si el usuario no escribe una)."""
    prod = item.get("producto")
    g = int(item.get("peso_unidad_g") or DEFAULT_PARAMS.get(prod, {}).get("peso_unidad_g", 0) or 0)
    maq = item.get("modalidad") == "maquila"
    if lang == "en":
        if prod == "cafe_tostado":
            d = f"Roasted coffee, {'ground' if item.get('molido') else 'whole bean'}, {g} g bags"
        elif prod == "pasta_cacao":
            d = f"Cocoa mass 100 %, {g} g tablets"
        elif prod == "chocolate":
            d = f"Chocolate {float(item.get('porcentaje_cacao') or 70):.0f} % cocoa, {g} g bars"
        else:
            d = "Product"
        return d + (" (toll processing)" if maq else "")
    if prod == "cafe_tostado":
        d = f"Café tostado {'molido' if item.get('molido') else 'en grano'}, bolsas de {g} g"
    elif prod == "pasta_cacao":
        d = f"Pasta de cacao 100 %, tabletas de {g} g"
    elif prod == "chocolate":
        d = f"Chocolate {float(item.get('porcentaje_cacao') or 70):.0f} % cacao, tabletas de {g} g"
    else:
        d = "Producto"
    return d + (" (maquila)" if maq else "")
