"""Configuración única de las plantillas HTML (Jinja2), compartida por todas las rutas."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from inventario import CODIGO_VERIFICACION
from inventario.dominio.reglas import cantidad_legible

# Nombre del negocio que se muestra en el sitio (un solo lugar para cambiarlo)
NOMBRE_NEGOCIO = "AGRO M&G"

# Honduras no usa horario de verano: UTC-6 todo el año. Una zona fija evita depender
# de la base de datos de zonas horarias del servidor (Vercel no siempre la trae).
ZONA_HONDURAS = timezone(timedelta(hours=-6), "CST")


def url_absoluta(request: Request, ruta: str) -> str:
    """URL completa (https://dominio/ruta), necesaria para Open Graph.

    Detrás del proxy de Vercel el esquema real llega en x-forwarded-proto.
    """
    esquema = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{esquema}://{request.url.netloc}{ruta}"


def formato_lempiras(valor: Decimal) -> str:
    """Decimal("1670") -> "L 1,670.00"."""
    return f"L {valor:,.2f}"


def formato_cantidad(valor: Decimal) -> str:
    """Sin ceros de más: Decimal("2.500") -> "2.5". Misma regla que usa el dominio (DRY)."""
    return cantidad_legible(valor)


def formato_fecha_hora(valor: datetime) -> str:
    """Fecha y hora de Honduras: 2026-12-02 23:15 UTC -> "02/12/2026 5:15 p. m."."""
    local = valor.astimezone(ZONA_HONDURAS)
    sufijo = "a. m." if local.hour < 12 else "p. m."
    hora = local.hour % 12 or 12
    return f"{local:%d/%m/%Y} {hora}:{local:%M} {sufijo}"


templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.globals.update(
    codigo_verificacion=CODIGO_VERIFICACION,
    nombre_negocio=NOMBRE_NEGOCIO,
    url_absoluta=url_absoluta,
)
templates.env.filters.update(
    lempiras=formato_lempiras, cantidad=formato_cantidad, fecha_hora=formato_fecha_hora
)
