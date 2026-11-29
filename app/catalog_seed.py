"""Catálogo inicial de productos (se siembra una sola vez si la tabla está vacía).

- Corporativos: el copy que antes estaba fijo en frontend/src/locales/pages.ts y
  translations.ts (mismos slugs → mismas URLs /products/coffee|cocoa|derivatives).
- Retail: ejemplos en BORRADOR y SIN precio; se completan y publican desde el portal.
Las cifras (lotes, TM/año) son las de lib/company.ts al momento de migrar; desde
ahora se editan en el CMS.
"""
from sqlalchemy.orm import Session

from app import models

PRODUCTOS_SEED = [
    {
        "slug": "coffee", "linea": "corporativo", "categoria": "cafe", "estado": "publicado",
        "destacado": True, "orden": 1, "origen": "VRAEM — Ayacucho / Cusco", "moq_kg": 1000,
        "contenido": {
            "es": {
                "nombre": "Café",
                "eyebrow": "Café",
                "resumen": "Pergamino, verde y tostado",
                "descripcion": "Café comercial y de exportación de 1 200 a 1 900 msnm, acopiado en nuestra red de origen y controlado lote por lote.",
                "ofertas": [
                    {"t": "Pergamino comercial", "d": "En volumen, sacos de yute de 69 kg. Venta EXW Ayacucho o con entrega en Lima."},
                    {"t": "Café de exportación", "d": "Pilado a oro/verde en planta aliada y exportado FOB Callao a través de una casa exportadora aliada."},
                    {"t": "Especialidad bajo pedido", "d": "Lotes 82+ SCA cuando el comprador lo solicita y hay disponibilidad en el valle."},
                ],
                "specs": [
                    ["Estado", "Pergamino comercial y de exportación (pilado a oro en planta aliada)"],
                    ["Zona", "VRAEM — Ayacucho / Cusco, 1 200–1 900 msnm"],
                    ["Humedad", "11 – 12 %"],
                    ["Factor de rendimiento", "Controlado por lote"],
                    ["Empaque", "Sacos de yute 69 kg (opción GrainPro)"],
                    ["Cosecha", "Abril – Setiembre"],
                    ["Volumen disponible", "Hasta 150 TM/año"],
                    ["Venta", "EXW Ayacucho / entrega Lima · export FOB Callao vía socio"],
                ],
            },
            "en": {
                "nombre": "Coffee",
                "eyebrow": "Coffee",
                "resumen": "Parchment, green and roasted",
                "descripcion": "Commercial and export-grade coffee grown at 1,200–1,900 masl, sourced through our origin network and checked lot by lot.",
                "ofertas": [
                    {"t": "Commercial parchment", "d": "In volume, 69 kg jute bags. Sold EXW Ayacucho or delivered Lima."},
                    {"t": "Export-grade coffee", "d": "Hulled to green at a partner plant and exported FOB Callao through a partner export house."},
                    {"t": "Specialty on request", "d": "82+ SCA lots when a buyer requests them and the valley has availability."},
                ],
                "specs": [
                    ["State", "Commercial and export-grade parchment (hulled to green at a partner plant)"],
                    ["Region", "VRAEM — Ayacucho / Cusco, 1,200–1,900 masl"],
                    ["Moisture", "11 – 12 %"],
                    ["Yield factor", "Controlled per lot"],
                    ["Packaging", "69 kg jute bags (GrainPro option)"],
                    ["Harvest", "April – September"],
                    ["Available volume", "Up to 150 MT/year"],
                    ["Sale terms", "EXW Ayacucho / delivered Lima · export FOB Callao via partner"],
                ],
            },
        },
    },
    {
        "slug": "cocoa", "linea": "corporativo", "categoria": "cacao", "estado": "publicado",
        "destacado": True, "orden": 2, "origen": "VRAEM — Ayacucho", "moq_kg": 1000,
        "contenido": {
            "es": {
                "nombre": "Cacao",
                "eyebrow": "Cacao",
                "resumen": "CCN-51 y corriente, desde 1 TM",
                "descripcion": "Cacao seco del VRAEM con fermentación y humedad verificadas en cada lote. Disponible todo el año, con pico de mayo a agosto.",
                "ofertas": [
                    {"t": "CCN-51", "d": "Alto rendimiento para industria. Sacos de yute de 64 kg."},
                    {"t": "Corriente / mezcla regional", "d": "Perfil típico del VRAEM, para licor y chocolate."},
                    {"t": "Fino de aroma bajo pedido", "d": "Según disponibilidad en el valle y requerimiento del comprador."},
                ],
                "specs": [
                    ["Tipos", "CCN-51 y cacao corriente / mezcla regional (VRAE)"],
                    ["Fermentación", "Verificada por lote"],
                    ["Humedad", "< 7,5 %"],
                    ["Grano / 100 g", "Según grado"],
                    ["Empaque", "Sacos de yute 64 kg"],
                    ["Cosecha", "Todo el año · pico Mayo – Agosto"],
                    ["Volumen disponible", "Hasta 350 TM/año"],
                    ["Venta", "EXW Ayacucho / entrega Lima"],
                ],
            },
            "en": {
                "nombre": "Cocoa",
                "eyebrow": "Cocoa",
                "resumen": "CCN-51 and common, from 1 MT",
                "descripcion": "Dried VRAEM cocoa with fermentation and moisture verified for every lot. Available year-round, peaking May to August.",
                "ofertas": [
                    {"t": "CCN-51", "d": "High yield for industry. 64 kg jute bags."},
                    {"t": "Common / regional blend", "d": "Typical VRAEM profile, for liquor and chocolate."},
                    {"t": "Fine flavour on request", "d": "Subject to valley availability and buyer requirements."},
                ],
                "specs": [
                    ["Types", "CCN-51 and common / regional-blend cocoa (VRAE)"],
                    ["Fermentation", "Verified per lot"],
                    ["Moisture", "< 7.5 %"],
                    ["Beans / 100 g", "By grade"],
                    ["Packaging", "64 kg jute bags"],
                    ["Harvest", "Year-round · peak May – August"],
                    ["Available volume", "Up to 350 MT/year"],
                    ["Sale terms", "EXW Ayacucho / delivered Lima"],
                ],
            },
        },
    },
    {
        "slug": "derivatives", "linea": "corporativo", "categoria": "derivado", "estado": "publicado",
        "destacado": True, "orden": 3, "origen": "Planta Wari, Ayacucho", "moq_kg": 5,
        "cotizador_codigo": "pasta_cacao",
        "contenido": {
            "es": {
                "nombre": "Derivados de cacao y café tostado",
                "eyebrow": "Derivados",
                "resumen": "Nibs, pasta, chocolate y café tostado",
                "descripcion": "Producidos en nuestra planta con habilitación sanitaria a partir de grano de nuestra propia red de acopio. Lo que requiere otro equipo lo resolvemos con plantas aliadas.",
                "ofertas": [
                    {"t": "Nibs de cacao", "d": "Tostados y descascarillados.", "moq": "Desde 25 kg", "propio": True},
                    {"t": "Licor / pasta de cacao", "d": "100 % cacao, refinado.", "moq": "Desde 25 kg", "propio": True},
                    {"t": "Chocolate y cobertura", "d": "En bloque o a granel. Temperado y moldeado con plantas aliadas.", "moq": "Desde 25 kg", "propio": True},
                    {"t": "Café tostado", "d": "En grano o molido, perfil de tueste por lote.", "moq": "Desde 5 kg", "propio": True},
                    {"t": "Polvo y manteca de cacao", "d": "Prensado en planta aliada.", "moq": "A cotizar", "propio": False},
                ],
            },
            "en": {
                "nombre": "Cocoa derivatives and roasted coffee",
                "eyebrow": "Derivatives",
                "resumen": "Nibs, paste, chocolate and roasted coffee",
                "descripcion": "Made in our sanitary-licensed plant from beans sourced through our own network. Anything that needs other equipment, we handle with partner plants.",
                "ofertas": [
                    {"t": "Cocoa nibs", "d": "Roasted and winnowed.", "moq": "From 25 kg", "propio": True},
                    {"t": "Cocoa liquor / paste", "d": "100% cocoa, refined.", "moq": "From 25 kg", "propio": True},
                    {"t": "Chocolate and couverture", "d": "In blocks or bulk. Tempering and moulding through partner plants.", "moq": "From 25 kg", "propio": True},
                    {"t": "Roasted coffee", "d": "Whole bean or ground, roast profile per lot.", "moq": "From 5 kg", "propio": True},
                    {"t": "Cocoa powder and butter", "d": "Pressed at a partner plant.", "moq": "On quote", "propio": False},
                ],
            },
        },
    },
    # --- Retail (borradores sin precio: completar en el portal) ---
    {
        "slug": "cafe-tostado-vraem", "linea": "retail", "categoria": "cafe", "estado": "borrador",
        "destacado": False, "orden": 1, "origen": "VRAEM — Ayacucho",
        "contenido": {
            "es": {
                "nombre": "Café tostado del VRAEM",
                "eyebrow": "Café",
                "resumen": "Tostado en nuestra planta de Ayacucho, en grano o molido.",
                "descripcion": "Café de altura del VRAEM tostado en lotes pequeños. Elige grano entero o molido para tu método.",
                "notas": [],
            },
            "en": {
                "nombre": "VRAEM roasted coffee",
                "eyebrow": "Coffee",
                "resumen": "Roasted at our Ayacucho plant, whole bean or ground.",
                "descripcion": "High-altitude VRAEM coffee roasted in small batches. Choose whole bean or ground for your brew method.",
                "notas": [],
            },
        },
        "presentaciones": [
            {"etiqueta": "250 g", "peso_g": 250, "molienda": "grano"},
            {"etiqueta": "250 g", "peso_g": 250, "molienda": "molido"},
            {"etiqueta": "500 g", "peso_g": 500, "molienda": "grano"},
            {"etiqueta": "1 kg", "peso_g": 1000, "molienda": "grano"},
        ],
    },
    {
        "slug": "nibs-de-cacao", "linea": "retail", "categoria": "cacao", "estado": "borrador",
        "destacado": False, "orden": 2, "origen": "VRAEM — Ayacucho",
        "contenido": {
            "es": {"nombre": "Nibs de cacao", "eyebrow": "Cacao",
                   "resumen": "Cacao tostado y descascarillado, listo para tu desayuno o repostería."},
            "en": {"nombre": "Cocoa nibs", "eyebrow": "Cocoa",
                   "resumen": "Roasted and winnowed cocoa, ready for breakfast or baking."},
        },
        "presentaciones": [
            {"etiqueta": "250 g", "peso_g": 250, "molienda": "na"},
            {"etiqueta": "500 g", "peso_g": 500, "molienda": "na"},
        ],
    },
    {
        "slug": "pasta-de-cacao", "linea": "retail", "categoria": "chocolate", "estado": "borrador",
        "destacado": False, "orden": 3, "origen": "VRAEM — Ayacucho",
        "contenido": {
            "es": {"nombre": "Pasta de cacao 100 %", "eyebrow": "Chocolate",
                   "resumen": "Licor de cacao puro, sin azúcar. Para taza, repostería o chocolate casero."},
            "en": {"nombre": "100% cocoa paste", "eyebrow": "Chocolate",
                   "resumen": "Pure cocoa liquor, no sugar. For drinking, baking or homemade chocolate."},
        },
        "presentaciones": [
            {"etiqueta": "250 g", "peso_g": 250, "molienda": "na"},
            {"etiqueta": "500 g", "peso_g": 500, "molienda": "na"},
        ],
    },
]


def seed_productos(db: Session) -> None:
    if db.query(models.Producto).count() > 0:
        return
    for data in PRODUCTOS_SEED:
        data = dict(data)
        pres = data.pop("presentaciones", [])
        p = models.Producto(imagenes=[], **data)
        p.presentaciones = [models.PresentacionProducto(orden=i, **pr) for i, pr in enumerate(pres)]
        db.add(p)
    print("Semilla: Catálogo de productos cargado con éxito.")
