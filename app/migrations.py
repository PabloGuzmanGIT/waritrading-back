"""Migraciones mínimas de esquema que `create_all` no cubre (agregar columnas).

`Base.metadata.create_all` crea tablas nuevas pero no modifica las existentes.
Aquí se agregan las columnas que falten, inspeccionando el esquema real, de modo
que es idempotente y seguro de correr en cada arranque. Cada sentencia va en su
propia transacción: en Postgres un error aborta la transacción entera.
"""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("uvicorn.error")

# tabla -> [(columna, DDL del tipo + default)]
_ADD_COLUMNS = {
    "users": [
        ("buyer_type", "VARCHAR"),
        ("status", "VARCHAR NOT NULL DEFAULT 'activo'"),
        ("company", "VARCHAR"),
        ("phone", "VARCHAR"),
        ("country", "VARCHAR"),
        ("auth_provider", "VARCHAR NOT NULL DEFAULT 'password'"),
        ("privacy_accepted_at", "TIMESTAMP"),
        ("privacy_version", "VARCHAR"),
        ("invited_by", "VARCHAR"),
        ("created_at", "TIMESTAMP"),
    ],
    "lotes_dashboard": [
        ("comentario", "TEXT"),
    ],
    "cotizaciones": [
        ("enviado_at", "TIMESTAMP"),
        ("enviado_a", "VARCHAR"),
        ("enviado_por", "VARCHAR"),
    ],
    "precios_diarios": [
        ("precio_zona_skg", "FLOAT"),
        ("margen_objetivo_skg", "FLOAT"),
        ("actualizado_por", "VARCHAR"),
        ("actualizado_at", "TIMESTAMP"),
    ],
}


def _run(engine: Engine, sql: str) -> None:
    try:
        with engine.begin() as conn:
            conn.execute(text(sql))
    except Exception as exc:  # noqa: BLE001 — se registra y se sigue
        logger.warning("Migración omitida (%s): %s", sql, exc)


def run_migrations(engine: Engine) -> None:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    is_pg = engine.dialect.name == "postgresql"

    for table, columns in _ADD_COLUMNS.items():
        if table not in tables:
            continue
        existing = {c["name"] for c in insp.get_columns(table)}
        for name, ddl in columns:
            if name not in existing:
                _run(engine, f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                logger.info("Migración: columna %s.%s agregada", table, name)

    if is_pg:
        # Cuentas solo-Google no tienen contraseña.
        _run(engine, "ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL")
        # Cacao fino de aroma: sin cotización de bolsa ni paridad.
        _run(engine, "ALTER TABLE precios_diarios ALTER COLUMN cotizacion_intl DROP NOT NULL")
        _run(engine, "ALTER TABLE precios_diarios ALTER COLUMN paridad_skg DROP NOT NULL")
        # El check de estados de lotes debe admitir 'cancelado'.
        _run(engine, "ALTER TABLE lotes_dashboard DROP CONSTRAINT IF EXISTS chk_estado_valido")
        _run(
            engine,
            "ALTER TABLE lotes_dashboard ADD CONSTRAINT chk_estado_valido CHECK "
            "(estado IN ('comprado', 'consolidado', 'entregado', 'cobrado', 'cancelado'))",
        )

    # Rol 'productor' pasa a llamarse 'socio' (decisión 2026-11-27).
    if "users" in tables:
        _run(engine, "UPDATE users SET role = 'socio' WHERE role = 'productor'")
