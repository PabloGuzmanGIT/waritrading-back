import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, Date, DateTime, JSON, ForeignKey, CheckConstraint
from sqlalchemy.orm import relationship
from app.database import Base
from app.timeutil import utcnow

# 1. Usuarios
class User(Base):
    __tablename__ = "users"

    email = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    name_en = Column(String, nullable=False)
    role = Column(String, nullable=False)  # ver app/roles.py
    # Nulo para cuentas que solo entran con Google (etapa final).
    password_hash = Column(String, nullable=True)
    buyer_type = Column(String, nullable=True)  # solo comprador: volumen | final
    status = Column(String, nullable=False, default="activo", server_default="activo")
    company = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    country = Column(String, nullable=True)
    auth_provider = Column(String, nullable=False, default="password", server_default="password")
    privacy_accepted_at = Column(DateTime, nullable=True)
    privacy_version = Column(String, nullable=True)
    invited_by = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=True, default=utcnow)


# 1b. Invitaciones a usuarios internos (admin, colaborador, almacén)
class Invitation(Base):
    __tablename__ = "invitations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    email = Column(String, nullable=False, index=True)
    role = Column(String, nullable=False)
    # Solo se guarda el hash SHA-256 del token; el token en claro va en el enlace.
    token_hash = Column(String, nullable=False, unique=True, index=True)
    invited_by = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    accepted_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)


# 1c. Historial de cambios (quién hizo qué y cuándo)
class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    at = Column(DateTime, nullable=False, index=True)
    actor_email = Column(String, nullable=True, index=True)  # nulo = sistema / anónimo
    action = Column(String, nullable=False)  # p. ej. user.register, invitation.create
    entity = Column(String, nullable=False)  # p. ej. user, invitation, lote
    entity_id = Column(String, nullable=True)
    detail = Column(JSON, nullable=True)

# 2. Artículos de Blog
class BlogPost(Base):
    __tablename__ = "blog_posts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    locale = Column(String, nullable=False)  # es, en
    title = Column(String, nullable=False)
    summary = Column(String, nullable=False)
    content = Column(String, nullable=False)
    cover_image = Column(String, nullable=False)
    secondary_image = Column(String, nullable=True)
    author = Column(String, nullable=False)
    date = Column(String, nullable=False)  # YYYY-MM-DD
    category = Column(String, nullable=False)

# 3. Tablero de Demandas B2B (Requerimientos Anónimos Públicos)
class Demand(Base):
    __tablename__ = "demands"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    company_name = Column(String, nullable=False)
    company_tax_id = Column(String, nullable=False)
    contact_email = Column(String, nullable=False)
    country = Column(String, nullable=False)
    country_code = Column(String, nullable=False)
    product = Column(String, nullable=False)
    product_en = Column(String, nullable=False)
    quantity_tons = Column(Float, nullable=False)
    target_price = Column(String, nullable=False)
    destination_port = Column(String, nullable=False)
    destination_port_en = Column(String, nullable=False)
    date_posted = Column(String, nullable=False)  # YYYY-MM-DD
    is_verified = Column(Boolean, default=True)

# 4. Trazabilidad QR / Lotes (Acceso Público)
class TraceabilityLot(Base):
    __tablename__ = "traceability_lots"

    lot_code = Column(String, primary_key=True, index=True)
    product = Column(String, nullable=False)
    product_en = Column(String, nullable=False)
    cooperative = Column(String, nullable=False)
    cooperative_en = Column(String, nullable=False)
    region = Column(String, nullable=False)
    harvest_date = Column(String, nullable=False)  # YYYY-MM-DD
    packing_date = Column(String, nullable=False)  # YYYY-MM-DD
    soil_metrics = Column(JSON, nullable=False)  # Contiene ph, organic_matter, etc.
    water_metrics = Column(JSON, nullable=False)  # Contiene source, purity_level, etc.
    destination_port = Column(String, nullable=False)
    destination_port_en = Column(String, nullable=False)
    shipment_date = Column(String, nullable=False)  # YYYY-MM-DD
    status = Column(String, nullable=False)
    status_en = Column(String, nullable=False)

# 5. Formulario de Contacto General
class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    company = Column(String, nullable=True)
    country = Column(String, nullable=False)
    product_interest = Column(String, nullable=False)
    volume_tons = Column(Float, nullable=True)
    message = Column(String, nullable=False)
    date_received = Column(String, nullable=False)  # ISO Datetime string

# 6. Puertos Logística
class PortLogistics(Base):
    __tablename__ = "ports_logistics"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    port = Column(String, nullable=False)
    port_en = Column(String, nullable=False)
    transit_days = Column(Integer, nullable=False)
    temperature_c = Column(Float, nullable=False)
    humidity_pct = Column(Integer, nullable=False)
    ventilation_cbm = Column(Integer, nullable=False)

# 7. Cosechas y Entregas (Flujo Productor / Administrador)
class HarvestDelivery(Base):
    __tablename__ = "harvest_deliveries"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    date = Column(String, nullable=False)  # YYYY-MM-DD
    product = Column(String, nullable=False)
    weight_kg = Column(Float, nullable=False)
    proposed_price_pen_kg = Column(Float, nullable=True)
    location = Column(String, nullable=False)
    status = Column(String, nullable=False, default="Registrado")  # Registrado, En Negociación, Precio Acordado, Completado
    price_paid_pen = Column(Float, default=0.0)
    producer_name = Column(String, nullable=False)
    producer_email = Column(String, nullable=False)

# 8. Precios calculados cada mañana (Precios Diarios)
class PrecioDiario(Base):
    __tablename__ = "precios_diarios"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    producto = Column(String, nullable=False)  # cafe_pergamino, cacao_conv, cacao_fino
    # Fino de aroma no tiene cotización de bolsa: cotizacion_intl y paridad nulas.
    cotizacion_intl = Column(Float, nullable=True)       # ¢/lb café | US$/t cacao
    tipo_cambio = Column(Float, nullable=False)
    paridad_skg = Column(Float, nullable=True)           # valor teórico S//kg
    compra_max_skg = Column(Float, nullable=False)       # según fórmula (ver app/pricing.py)
    compra_publicada_skg = Column(Float, nullable=True)  # lo que ve el equipo (puede ajustarse a mano)
    venta_ref_skg = Column(Float, nullable=True)         # mejor cotización exportador
    precio_zona_skg = Column(Float, nullable=True)       # lo que se paga hoy en el valle (lo ingresa el admin)
    margen_objetivo_skg = Column(Float, nullable=True)
    actualizado_por = Column(String, nullable=True)
    actualizado_at = Column(DateTime, nullable=True)
    fuente = Column(String, default="n8n")

    __table_args__ = (
        CheckConstraint(producto.in_(['cafe_pergamino', 'cacao_conv', 'cacao_fino']), name='chk_producto_valido'),
    )

# 9. Lotes Comprados para Dashboard
class LoteDashboard(Base):
    __tablename__ = "lotes_dashboard"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ciclo_id = Column(Integer, ForeignKey("ciclos.id"), nullable=True)
    producto = Column(String, nullable=False)
    fecha_compra = Column(Date, nullable=False)
    kg = Column(Float, nullable=False)
    precio_compra_skg = Column(Float, nullable=False)
    humedad_pct = Column(Float, nullable=True)
    comprador = Column(String, nullable=True)                        # exportador comprometido
    precio_venta_pactado_skg = Column(Float, nullable=True)          # NULL = alerta sin calzar
    fecha_entrega = Column(Date, nullable=True)
    fecha_cobro = Column(Date, nullable=True)
    precio_venta_real_skg = Column(Float, nullable=True)
    merma_pct = Column(Float, default=0.0)
    costos_skg = Column(Float, default=1.15)                         # flete+estiba+retención
    estado = Column(String, default="comprado")                      # comprado, consolidado, entregado, cobrado, cancelado
    comentario = Column(String, nullable=True)                       # comentario o motivo de cancelación/edición

    ciclo = relationship("Ciclo", back_populates="lotes")

    __table_args__ = (
        CheckConstraint(estado.in_(['comprado', 'consolidado', 'entregado', 'cobrado', 'cancelado']), name='chk_estado_valido'),
    )

# 10. Agrupador quincenal de rotación (Ciclos)
class Ciclo(Base):
    __tablename__ = "ciclos"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    nombre = Column(String, nullable=False)                           # ej. '2026-08-C1'
    fecha_inicio = Column(Date, nullable=True)
    fecha_fin = Column(Date, nullable=True)
    capital_desplegado = Column(Float, nullable=True)
    estado = Column(String, default="activo")                         # activo, cerrado

    lotes = relationship("LoteDashboard", back_populates="ciclo")

# 11. Proyección del escenario base
class ProyeccionMensual(Base):
    __tablename__ = "proyeccion_mensual"

    mes = Column(Date, primary_key=True)  # Primer día del mes
    margen_plan = Column(Float, nullable=False)
    cuota_plan = Column(Float, nullable=False)
    gastos_plan = Column(Float, nullable=False)
    caja_plan = Column(Float, nullable=False)

# 12. Registro de eventos de mercado
class EventoMercado(Base):
    __tablename__ = "eventos_mercado"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    titulo = Column(String, nullable=False)
    detalle = Column(String, nullable=False)
    impacto = Column(String, nullable=False)  # alcista, bajista, neutro
    producto = Column(String, nullable=True)

    __table_args__ = (
        CheckConstraint(impacto.in_(['alcista', 'bajista', 'neutro']), name='chk_impacto_valido'),
    )

# 13. Pagos de cuotas, préstamos y gastos de caja
class MovimientoCaja(Base):
    __tablename__ = "movimientos_caja"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    tipo = Column(String, nullable=False)  # cuota, gasto_fijo, margen_cobrado, otro
    monto = Column(Float, nullable=False)
    nota = Column(String, nullable=True)

    __table_args__ = (
        CheckConstraint(tipo.in_(['cuota', 'gasto_fijo', 'margen_cobrado', 'otro']), name='chk_tipo_caja_valido'),
    )


# ==============================================================================
# Cotizador de producto final y maquila
# ==============================================================================

class ParametroCosteo(Base):
    """Parámetros de costeo editables por producto (sobrescriben DEFAULT_PARAMS)."""
    __tablename__ = "parametros_costeo"

    producto = Column(String, primary_key=True)  # cafe_tostado | pasta_cacao | chocolate
    data = Column(JSON, nullable=False)
    actualizado_por = Column(String, nullable=True)
    actualizado_at = Column(DateTime, nullable=True)


class Cotizacion(Base):
    __tablename__ = "cotizaciones"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    numero = Column(String, nullable=False, unique=True, index=True)  # COT-2026-0001
    fecha = Column(Date, nullable=False)                               # fecha Lima
    estado = Column(String, nullable=False, default="borrador")        # borrador | enviada | aceptada | rechazada
    cliente_nombre = Column(String, nullable=False)
    cliente_empresa = Column(String, nullable=True)
    cliente_email = Column(String, nullable=True)
    cliente_pais = Column(String, nullable=True)
    cliente_doc = Column(String, nullable=True)                        # RUC / Tax ID
    moneda = Column(String, nullable=False, default="PEN")             # PEN | USD
    tipo_cambio = Column(Float, nullable=True)                         # S/ por US$ (si moneda USD)
    validez_dias = Column(Integer, nullable=False, default=15)
    condiciones = Column(String, nullable=True)                        # plazo, pago, entrega (texto libre)
    notas_internas = Column(String, nullable=True)
    items = Column(JSON, nullable=False)                               # ver app/quotes.py
    total_pen = Column(Float, nullable=False)
    total_moneda = Column(Float, nullable=False)
    origen = Column(String, nullable=False, default="manual")          # manual | correo
    texto_origen = Column(String, nullable=True)                       # mensaje del cliente pegado como referencia
    creado_por = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False)
    actualizado_por = Column(String, nullable=True)
    updated_at = Column(DateTime, nullable=True)
    enviado_at = Column(DateTime, nullable=True)                       # último envío por correo
    enviado_a = Column(String, nullable=True)
    enviado_por = Column(String, nullable=True)


# ==============================================================================
# Capacitaciones (ver app/training.py)
# ==============================================================================

class Curso(Base):
    """Curso del catálogo. Los textos van en `contenido` = {"es": {...}, "en": {...}}
    con las claves: titulo, resumen, publico, aprendizajes[], temario[], incluye[]."""
    __tablename__ = "cursos"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slug = Column(String, nullable=False, unique=True, index=True)
    categoria = Column(String, nullable=False)          # cafe | cacao | tostado | marketing | origen | corporativo
    formato = Column(String, nullable=False)            # planta | in_company | gira
    nivel = Column(String, nullable=False, default="inicial")  # inicial | intermedio | avanzado
    duracion_horas = Column(Float, nullable=True)
    precio_referencial_pen = Column(Float, nullable=True)  # null = "Consultar"
    estado = Column(String, nullable=False, default="en_preparacion")  # borrador | en_preparacion | abierto | cerrado
    destacado = Column(Boolean, nullable=False, default=False)
    orden = Column(Integer, nullable=False, default=0)
    imagen_url = Column(String, nullable=True)
    contenido = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=True, default=utcnow)
    updated_at = Column(DateTime, nullable=True)
    actualizado_por = Column(String, nullable=True)


class EdicionCurso(Base):
    """Fecha concreta de un curso. Se confirma solo si se llega al cupo mínimo
    (se contrata un especialista) antes de `fecha_limite_confirmacion`."""
    __tablename__ = "ediciones_curso"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    curso_id = Column(Integer, ForeignKey("cursos.id"), nullable=False, index=True)
    fecha_inicio = Column(Date, nullable=False)
    lugar = Column(String, nullable=False, default="Planta Wari, Ayacucho")
    cupo_minimo = Column(Integer, nullable=False)
    cupo_maximo = Column(Integer, nullable=False)
    fecha_limite_confirmacion = Column(Date, nullable=False)
    precio_pen = Column(Float, nullable=False)
    adelanto_pen = Column(Float, nullable=False, default=0)
    # Costos: solo staff (nunca en la API pública).
    honorario_especialista_pen = Column(Float, nullable=False, default=0)
    viaticos_pen = Column(Float, nullable=False, default=0)
    costos_fijos_pen = Column(Float, nullable=False, default=0)
    insumos_por_persona_pen = Column(Float, nullable=False, default=0)
    estado = Column(String, nullable=False, default="tentativa")  # tentativa | confirmada | reprogramada | cancelada | realizada
    notas = Column(String, nullable=True)
    minimo_avisado_at = Column(DateTime, nullable=True)  # alerta "se llegó al mínimo" ya enviada
    created_at = Column(DateTime, nullable=True, default=utcnow)
    creado_por = Column(String, nullable=True)


class InteresCurso(Base):
    """Lista de interés (sin compromiso) desde la web."""
    __tablename__ = "intereses_curso"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    curso_id = Column(Integer, ForeignKey("cursos.id"), nullable=True, index=True)  # null = solicitud corporativa genérica
    edicion_id = Column(Integer, ForeignKey("ediciones_curso.id"), nullable=True)
    tipo = Column(String, nullable=False, default="individual")  # individual | corporativo
    nombre = Column(String, nullable=False)
    email = Column(String, nullable=True)
    whatsapp = Column(String, nullable=True)
    empresa = Column(String, nullable=True)
    ciudad = Column(String, nullable=True)
    n_personas = Column(Integer, nullable=True)
    mensaje = Column(String, nullable=True)
    idioma = Column(String, nullable=True)
    estado = Column(String, nullable=False, default="nuevo")  # nuevo | contactado | inscrito | descartado
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Inscripcion(Base):
    """Participante de una edición. El pago se cobra fuera del sistema (Yape /
    transferencia) y aquí solo se registra su estado."""
    __tablename__ = "inscripciones_curso"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    edicion_id = Column(Integer, ForeignKey("ediciones_curso.id"), nullable=False, index=True)
    interes_id = Column(Integer, ForeignKey("intereses_curso.id"), nullable=True)
    nombre = Column(String, nullable=False)
    email = Column(String, nullable=True)
    whatsapp = Column(String, nullable=True)
    estado_pago = Column(String, nullable=False, default="interesado")  # interesado | separo | pagado | devuelto
    monto_pagado_pen = Column(Float, nullable=False, default=0)
    asistio = Column(Boolean, nullable=False, default=False)
    notas = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


# ------------------------------------------------------------------------------
# Catálogo de productos (CMS del portal). Alimenta /tienda (retail, con precio)
# y /products (corporativo, sin precio: MOQ + cotización).
# ------------------------------------------------------------------------------

class Producto(Base):
    """Producto del catálogo. Textos por idioma en `contenido` =
    {"es": {...}, "en": {...}, "ja"?: {...}} con las claves: nombre, eyebrow,
    resumen, descripcion, notas[], ofertas[{t, d, moq?, propio?}], specs[[label, valor]].
    `imagenes` = [{url, public_id?, alt: {es, en}}]; la primera es la portada."""
    __tablename__ = "productos"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slug = Column(String, nullable=False, unique=True, index=True)
    linea = Column(String, nullable=False, index=True)       # retail | corporativo
    categoria = Column(String, nullable=False)               # cafe | cacao | chocolate | derivado | maquila | private_label
    estado = Column(String, nullable=False, default="borrador")  # borrador | publicado | archivado
    destacado = Column(Boolean, nullable=False, default=False)
    orden = Column(Integer, nullable=False, default=0)
    origen = Column(String, nullable=True)
    moq_kg = Column(Float, nullable=True)                    # solo corporativo
    propio = Column(Boolean, nullable=False, default=True)   # planta propia vs. aliada
    cotizador_codigo = Column(String, nullable=True)         # clave de ParametroCosteo
    contenido = Column(JSON, nullable=False)
    imagenes = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime, nullable=True, default=utcnow)
    updated_at = Column(DateTime, nullable=True)
    actualizado_por = Column(String, nullable=True)

    presentaciones = relationship(
        "PresentacionProducto", back_populates="producto",
        cascade="all, delete-orphan", order_by="PresentacionProducto.orden",
    )


class PresentacionProducto(Base):
    """Presentación vendible (peso + molienda). `precio_pen` solo se expone en la
    API pública si el producto es retail."""
    __tablename__ = "presentaciones_producto"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False, index=True)
    etiqueta = Column(String, nullable=False)                # "250 g"
    peso_g = Column(Integer, nullable=True)
    molienda = Column(String, nullable=False, default="na")  # grano | molido | na
    precio_pen = Column(Float, nullable=True)
    sku = Column(String, nullable=True)
    disponible = Column(Boolean, nullable=False, default=True)
    orden = Column(Integer, nullable=False, default=0)

    producto = relationship("Producto", back_populates="presentaciones")
