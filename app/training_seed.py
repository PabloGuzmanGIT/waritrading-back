"""Catálogo inicial de capacitaciones (se siembra una sola vez si la tabla está vacía).

Cursos genéricos, dictables con el equipo actual de la planta (tostador de 5 kg y
línea pequeña de cacao). Todos arrancan "en preparación": sin fechas, sin
instructores y sin avales externos. Se editan desde el portal.
"""
from sqlalchemy.orm import Session

from app import models

CURSOS_SEED = [
    {
        "slug": "cata-cafe",
        "categoria": "cafe",
        "formato": "planta",
        "nivel": "inicial",
        "duracion_horas": 5,
        "destacado": True,
        "orden": 1,
        "contenido": {
            "es": {
                "titulo": "Introducción a la cata de café",
                "resumen": "Aprende a oler, probar y describir un café como lo hacen compradores y tostadores. Sesión práctica con cafés del VRAEM y otros orígenes.",
                "publico": "Público general, baristas, personal de cafeterías y emprendedores",
                "aprendizajes": [
                    "Reconocer aromas, acidez, dulzor, cuerpo y defectos comunes",
                    "Seguir un protocolo de catación paso a paso",
                    "Usar un formato de evaluación sencillo para comparar cafés",
                    "Entender cómo el origen y el proceso cambian la taza",
                ],
                "temario": [
                    "Del cerezo a la taza: qué determina la calidad",
                    "Preparación de la mesa de cata y molienda",
                    "Fragancia, aroma y sabor: vocabulario básico",
                    "Práctica de catación con varias muestras",
                    "Defectos frecuentes y cómo detectarlos",
                ],
                "incluye": ["Muestras de café", "Material de cata", "Guía impresa", "Certificado de participación"],
            },
            "en": {
                "titulo": "Introduction to coffee cupping",
                "resumen": "Learn to smell, taste and describe coffee the way buyers and roasters do. Hands-on session with VRAEM and other origins.",
                "publico": "General public, baristas, café staff and entrepreneurs",
                "aprendizajes": [
                    "Recognise aroma, acidity, sweetness, body and common defects",
                    "Follow a step-by-step cupping protocol",
                    "Use a simple score sheet to compare coffees",
                    "Understand how origin and processing change the cup",
                ],
                "temario": [
                    "From cherry to cup: what drives quality",
                    "Setting up the cupping table and grinding",
                    "Fragrance, aroma and flavour: basic vocabulary",
                    "Cupping practice with several samples",
                    "Frequent defects and how to spot them",
                ],
                "incluye": ["Coffee samples", "Cupping materials", "Printed guide", "Certificate of attendance"],
            },
        },
    },
    {
        "slug": "tostado-cafe",
        "categoria": "tostado",
        "formato": "planta",
        "nivel": "inicial",
        "duracion_horas": 8,
        "destacado": True,
        "orden": 2,
        "contenido": {
            "es": {
                "titulo": "Taller de tostado: del grano verde a la taza",
                "resumen": "Taller práctico en nuestro tostador de 5 kg. Tuestas tus propios lotes, comparas perfiles y te llevas el café que tostaste.",
                "publico": "Emprendedores, cafeterías y quienes quieren lanzar su propia marca de café",
                "aprendizajes": [
                    "Evaluar café verde antes de tostar (humedad, tamaño, defectos)",
                    "Entender las etapas del tostado y el primer crack",
                    "Registrar y repetir un perfil de tueste",
                    "Relacionar el perfil con el sabor en taza",
                ],
                "temario": [
                    "Café verde: calidad, humedad y almacenamiento",
                    "Cómo funciona un tostador de tambor",
                    "Curva de tueste: secado, Maillard y desarrollo",
                    "Práctica: dos perfiles distintos del mismo café",
                    "Enfriado, reposo, empaque y cata de lo tostado",
                ],
                "incluye": ["Café verde para la práctica", "Uso del tostador de 5 kg", "Café tostado para llevar", "Certificado de participación"],
            },
            "en": {
                "titulo": "Roasting workshop: from green bean to cup",
                "resumen": "Hands-on workshop on our 5 kg roaster. Roast your own batches, compare profiles and take home the coffee you roasted.",
                "publico": "Entrepreneurs, cafés and anyone planning their own coffee brand",
                "aprendizajes": [
                    "Assess green coffee before roasting (moisture, size, defects)",
                    "Understand roast stages and first crack",
                    "Log and repeat a roast profile",
                    "Link the roast profile to flavour in the cup",
                ],
                "temario": [
                    "Green coffee: quality, moisture and storage",
                    "How a drum roaster works",
                    "The roast curve: drying, Maillard and development",
                    "Practice: two profiles of the same coffee",
                    "Cooling, resting, packing and cupping the result",
                ],
                "incluye": ["Green coffee for practice", "Use of the 5 kg roaster", "Roasted coffee to take home", "Certificate of attendance"],
            },
        },
    },
    {
        "slug": "cacao-chocolate",
        "categoria": "cacao",
        "formato": "planta",
        "nivel": "inicial",
        "duracion_horas": 8,
        "destacado": True,
        "orden": 3,
        "contenido": {
            "es": {
                "titulo": "Del cacao al chocolate",
                "resumen": "Recorre todo el proceso en nuestra línea de cacao: tostado, descascarillado, refinado y moldeado. Sales con tu propio chocolate.",
                "publico": "Público general, chocolateros emergentes y pastelería",
                "aprendizajes": [
                    "Reconocer un buen grano de cacao seco y fermentado",
                    "Tostar y descascarillar cacao a pequeña escala",
                    "Refinar pasta y entender las proporciones de una tableta",
                    "Catar chocolate y describir su origen",
                ],
                "temario": [
                    "Cacao del VRAEM: variedades, fermentación y secado",
                    "Prueba de corte y calidad del grano",
                    "Tostado y descascarillado",
                    "Refinado, formulación y moldeado",
                    "Cata de chocolate",
                ],
                "incluye": ["Cacao para la práctica", "Uso de la línea de cacao", "Chocolate elaborado para llevar", "Certificado de participación"],
            },
            "en": {
                "titulo": "From cocoa bean to chocolate",
                "resumen": "Go through the whole process on our cocoa line: roasting, winnowing, refining and moulding. You leave with your own chocolate.",
                "publico": "General public, emerging chocolate makers and pastry professionals",
                "aprendizajes": [
                    "Recognise a well-fermented, dry cocoa bean",
                    "Roast and winnow cocoa at small scale",
                    "Refine liquor and understand bar formulation",
                    "Taste chocolate and describe its origin",
                ],
                "temario": [
                    "VRAEM cocoa: varieties, fermentation and drying",
                    "Cut test and bean quality",
                    "Roasting and winnowing",
                    "Refining, formulation and moulding",
                    "Chocolate tasting",
                ],
                "incluye": ["Cocoa for practice", "Use of the cocoa line", "Chocolate to take home", "Certificate of attendance"],
            },
        },
    },
    {
        "slug": "poscosecha",
        "categoria": "cafe",
        "formato": "in_company",
        "nivel": "inicial",
        "duracion_horas": 8,
        "destacado": False,
        "orden": 4,
        "contenido": {
            "es": {
                "titulo": "Calidad y poscosecha para productores",
                "resumen": "Buenas prácticas de cosecha, fermentación y secado de café y cacao para vender mejor. Lo dictamos en planta o en tu cooperativa.",
                "publico": "Productores, cooperativas y asociaciones",
                "aprendizajes": [
                    "Cosechar en el punto correcto de madurez",
                    "Fermentar y secar sin perder calidad",
                    "Medir humedad y evitar mohos y olores",
                    "Entender qué pagan los compradores y por qué",
                ],
                "temario": [
                    "Qué mira el comprador en un lote",
                    "Cosecha selectiva y despulpado (café)",
                    "Fermentación en cajón (cacao) y en tanque (café)",
                    "Secado y control de humedad",
                    "Almacenamiento y trazabilidad básica del lote",
                ],
                "incluye": ["Material práctico", "Demostración de medición de humedad", "Certificado de participación"],
            },
            "en": {
                "titulo": "Quality and post-harvest for producers",
                "resumen": "Good harvest, fermentation and drying practices for coffee and cocoa to get better prices. Delivered at our plant or at your cooperative.",
                "publico": "Producers, cooperatives and associations",
                "aprendizajes": [
                    "Harvest at the right ripeness",
                    "Ferment and dry without losing quality",
                    "Measure moisture and prevent mould and off-odours",
                    "Understand what buyers pay for and why",
                ],
                "temario": [
                    "What buyers look for in a lot",
                    "Selective picking and pulping (coffee)",
                    "Box fermentation (cocoa) and tank fermentation (coffee)",
                    "Drying and moisture control",
                    "Storage and basic lot traceability",
                ],
                "incluye": ["Practical materials", "Moisture measurement demo", "Certificate of attendance"],
            },
        },
    },
    {
        "slug": "marketing-marca",
        "categoria": "marketing",
        "formato": "planta",
        "nivel": "inicial",
        "duracion_horas": 5,
        "destacado": False,
        "orden": 5,
        "contenido": {
            "es": {
                "titulo": "Crea y vende tu marca de café o cacao",
                "resumen": "De la idea al producto en el anaquel: posicionamiento, empaque, costos, precio y canales de venta para una marca pequeña.",
                "publico": "Emprendedores, cafeterías y productores que quieren vender producto terminado",
                "aprendizajes": [
                    "Definir a quién le vendes y por qué te elegiría",
                    "Calcular el costo real de una bolsa o tableta y fijar precio",
                    "Elegir empaque y requisitos básicos de etiquetado",
                    "Vender en redes, tiendas y ferias sin gastar de más",
                ],
                "temario": [
                    "Historia de origen y propuesta de valor",
                    "Costeo y precio: del grano a la bolsa",
                    "Empaque, etiqueta y registro sanitario: lo básico",
                    "Canales: redes sociales, tiendas, cafeterías y ferias",
                    "Producir sin planta propia: maquila y marca privada",
                ],
                "incluye": ["Plantilla de costeo", "Guía de canales de venta", "Certificado de participación"],
            },
            "en": {
                "titulo": "Build and sell your coffee or cocoa brand",
                "resumen": "From idea to shelf: positioning, packaging, costing, pricing and sales channels for a small brand.",
                "publico": "Entrepreneurs, cafés and producers who want to sell finished products",
                "aprendizajes": [
                    "Define who you sell to and why they would choose you",
                    "Work out the real cost of a bag or bar and set a price",
                    "Choose packaging and basic labelling requirements",
                    "Sell on social media, in shops and at fairs without overspending",
                ],
                "temario": [
                    "Origin story and value proposition",
                    "Costing and pricing: from bean to bag",
                    "Packaging, labelling and sanitary registration basics",
                    "Channels: social media, shops, cafés and fairs",
                    "Producing without your own plant: toll processing and private label",
                ],
                "incluye": ["Costing template", "Sales channel guide", "Certificate of attendance"],
            },
        },
    },
    {
        "slug": "gira-origen",
        "categoria": "origen",
        "formato": "gira",
        "nivel": "inicial",
        "duracion_horas": 16,
        "destacado": True,
        "orden": 6,
        "contenido": {
            "es": {
                "titulo": "Gira de origen VRAEM",
                "resumen": "Experiencia vivencial en fincas de café y cacao del VRAEM: cosecha, beneficio, fermentación y cata con los productores.",
                "publico": "Baristas, tostadores, compradores, chocolateros y viajeros interesados en el origen",
                "aprendizajes": [
                    "Ver de cerca cómo se produce el café y el cacao que compras",
                    "Participar en cosecha, beneficio y secado",
                    "Catar en origen y conversar con productores",
                    "Entender la cadena de valor desde la chacra",
                ],
                "temario": [
                    "Llegada y contexto del valle",
                    "Visita a finca de café: cosecha y beneficio",
                    "Visita a finca de cacao: fermentación y secado",
                    "Cata en origen",
                    "Cierre en planta: tostado y degustación",
                ],
                "incluye": ["Visitas guiadas a fincas", "Cata en origen", "Certificado de participación"],
            },
            "en": {
                "titulo": "VRAEM origin trip",
                "resumen": "Hands-on experience on VRAEM coffee and cocoa farms: harvest, processing, fermentation and cupping with the producers.",
                "publico": "Baristas, roasters, buyers, chocolate makers and origin-curious travellers",
                "aprendizajes": [
                    "See first-hand how the coffee and cocoa you buy are produced",
                    "Take part in harvesting, processing and drying",
                    "Cup at origin and talk with producers",
                    "Understand the value chain from the farm",
                ],
                "temario": [
                    "Arrival and valley context",
                    "Coffee farm visit: harvest and wet milling",
                    "Cocoa farm visit: fermentation and drying",
                    "Cupping at origin",
                    "Wrap-up at the plant: roasting and tasting",
                ],
                "incluye": ["Guided farm visits", "Cupping at origin", "Certificate of attendance"],
            },
        },
    },
]


def seed_cursos(db: Session) -> None:
    if db.query(models.Curso).count() > 0:
        return
    for data in CURSOS_SEED:
        db.add(models.Curso(estado="en_preparacion", **data))
    print("Semilla: Catálogo de capacitaciones cargado con éxito.")
