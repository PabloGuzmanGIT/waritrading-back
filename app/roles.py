"""Roles del sistema (fuente única).

- Internos (se invitan por email desde un admin): admin, colaborador, almacen.
- Externos (se registran solos y quedan activos de inmediato): socio, comprador.
  El comprador tiene un subtipo: `volumen` (exportador/mayorista) o `final`
  (producto terminado o maquila).
"""

ADMIN = "admin"
COLABORADOR = "colaborador"
ALMACEN = "almacen"
SOCIO = "socio"
COMPRADOR = "comprador"

INTERNAL_ROLES = (ADMIN, COLABORADOR, ALMACEN)
EXTERNAL_ROLES = (SOCIO, COMPRADOR)
ALL_ROLES = INTERNAL_ROLES + EXTERNAL_ROLES

BUYER_TYPES = ("volumen", "final")

STATUS_ACTIVE = "activo"
STATUS_SUSPENDED = "suspendido"
STATUSES = (STATUS_ACTIVE, STATUS_SUSPENDED)

# Versión del texto de consentimiento (Ley 29733). Subirla si cambia el texto.
PRIVACY_VERSION = "2026-11"
