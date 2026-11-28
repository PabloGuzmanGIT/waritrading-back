"""Fechas en UTC sin zona (naive): así se guardan igual en SQLite y en Postgres
(columnas TIMESTAMP sin zona). Para mostrar, el frontend convierte a America/Lima."""
import datetime


def utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
