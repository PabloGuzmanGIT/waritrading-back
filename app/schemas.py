import datetime
from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional, Dict, Any

# Precios del día
class MarketPricesResponse(BaseModel):
    cacao_international: float
    cafe_international: float
    cacao_local: float
    cafe_local: float
    last_updated: str
    price_history: Dict[str, Any]
    dates: List[str]

# Artículos de Blog
class BlogPost(BaseModel):
    id: int
    locale: str
    title: str
    summary: str
    content: str
    cover_image: str
    secondary_image: Optional[str] = None
    author: str
    date: str
    category: str

class BlogPostCreate(BaseModel):
    locale: str
    title: str
    summary: str
    content: str
    cover_image: str
    secondary_image: Optional[str] = None
    author: str
    category: str

# Requerimientos B2B (Demandas)
class DemandPublic(BaseModel):
    id: int
    country: str
    country_code: str
    product: str
    product_en: str
    quantity_tons: float
    target_price: str
    destination_port: str
    destination_port_en: str
    date_posted: str
    is_verified: bool

class DemandCreate(BaseModel):
    company_name: str
    company_tax_id: str
    contact_email: EmailStr
    country: str
    country_code: str
    product: str
    product_en: str
    quantity_tons: float
    target_price: str
    destination_port: str
    destination_port_en: str

# Trazabilidad
class SoilMetrics(BaseModel):
    ph: float
    organic_matter: str
    organic_matter_en: str
    type: str
    type_en: str

class WaterMetrics(BaseModel):
    source: str
    source_en: str
    purity_level: str
    irrigation_type: str
    irrigation_type_en: str

class TraceabilityLot(BaseModel):
    lot_code: str
    product: str
    product_en: str
    cooperative: str
    cooperative_en: str
    region: str
    harvest_date: str
    packing_date: str
    soil_metrics: SoilMetrics
    water_metrics: WaterMetrics
    destination_port: str
    destination_port_en: str
    shipment_date: str
    status: str
    status_en: str

# Autenticación
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class UserProfile(BaseModel):
    email: EmailStr
    name: str
    name_en: str
    role: str
    buyer_type: Optional[str] = None
    status: Optional[str] = None
    company: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserProfile

# Formulario de Contacto
class ContactRequest(BaseModel):
    name: str
    # Opcional solo para quien ofrece su producción: muchos productores no usan
    # correo y dejan su teléfono en `message`.
    email: Optional[EmailStr] = None
    company: Optional[str] = None
    country: str
    product_interest: str
    volume_tons: Optional[float] = None
    message: str
    # Trampa antispam: campo oculto en el formulario que solo llenan los bots.
    website: Optional[str] = None

# Puertos Logística
class PortLogistics(BaseModel):
    port: str
    port_en: str
    transit_days: int
    temperature_c: float
    humidity_pct: int
    ventilation_cbm: int

# Cosechas y Entregas (Flujo Productor -> Admin)
class HarvestCreate(BaseModel):
    product: str
    weight_kg: float
    proposed_price_pen_kg: Optional[float] = None
    location: Optional[str] = "No especificada"

class HarvestDelivery(BaseModel):
    id: int
    date: str
    product: str
    weight_kg: float
    proposed_price_pen_kg: Optional[float] = None
    location: str
    status: str
    price_paid_pen: float
    producer_name: str
    producer_email: EmailStr

class HarvestActionRequest(BaseModel):
    action: str  # 'negotiate', 'agree_price', 'complete'
    price_pen_kg: Optional[float] = None

class DirectPurchaseCreate(BaseModel):
    producer_name: str
    product: str
    weight_kg: float
    price_paid_pen_kg: float
    location: Optional[str] = "No especificada"
    humedad_pct: Optional[float] = None
    comprador: Optional[str] = None
    precio_venta_pactado_skg: Optional[float] = None


# ==============================================================================
# Cuentas: registro, invitaciones y gestión de usuarios
# ==============================================================================
from typing import Literal  # noqa: E402


class RegisterRequest(BaseModel):
    """Registro libre de socios y compradores (quedan activos de inmediato)."""
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Literal["socio", "comprador"]
    buyer_type: Optional[Literal["volumen", "final"]] = None
    company: Optional[str] = Field(default=None, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=40)
    country: Optional[str] = Field(default=None, max_length=80)
    accept_privacy: bool


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Literal["admin", "colaborador", "almacen"]


class InvitationInfo(BaseModel):
    email: EmailStr
    role: str
    expires_at: datetime.datetime


class InvitationOut(BaseModel):
    id: int
    email: EmailStr
    role: str
    invited_by: str
    created_at: datetime.datetime
    expires_at: datetime.datetime
    status: str  # pendiente | aceptada | vencida | revocada
    invite_url: Optional[str] = None  # solo al crearla (para compartir por WhatsApp)
    email_sent: Optional[bool] = None


class InvitationAccept(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=40)
    accept_privacy: bool


class UserAdminOut(BaseModel):
    email: EmailStr
    name: str
    role: str
    buyer_type: Optional[str] = None
    status: str
    company: Optional[str] = None
    phone: Optional[str] = None
    country: Optional[str] = None
    auth_provider: str
    invited_by: Optional[str] = None
    created_at: Optional[datetime.datetime] = None


class UserAdminUpdate(BaseModel):
    role: Optional[Literal["admin", "colaborador", "almacen", "socio", "comprador"]] = None
    buyer_type: Optional[Literal["volumen", "final"]] = None
    status: Optional[Literal["activo", "suspendido"]] = None


class AuditOut(BaseModel):
    id: int
    at: datetime.datetime
    actor_email: Optional[str] = None
    action: str
    entity: str
    entity_id: Optional[str] = None
    detail: Optional[dict] = None
