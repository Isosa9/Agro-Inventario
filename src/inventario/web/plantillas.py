"""Configuración única de las plantillas HTML (Jinja2), compartida por todas las rutas."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from inventario import CODIGO_VERIFICACION
from inventario.dominio.reglas import cantidad_legible
from inventario.dominio.reportes import ZONA_TIENDA

# Nombre del negocio que se muestra en el sitio (un solo lugar para cambiarlo)
NOMBRE_NEGOCIO = "AGRO M&G"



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


DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def formato_hora(valor: datetime) -> str:
    """Hora de Honduras: 2026-12-02 23:15 UTC -> "5:15 p. m."."""
    local = valor.astimezone(ZONA_TIENDA)
    sufijo = "a. m." if local.hour < 12 else "p. m."
    return f"{local.hour % 12 or 12}:{local:%M} {sufijo}"


def formato_fecha_hora(valor: datetime) -> str:
    """Fecha y hora de Honduras: 2026-12-02 23:15 UTC -> "02/12/2026 5:15 p. m."."""
    return f"{valor.astimezone(ZONA_TIENDA):%d/%m/%Y} {formato_hora(valor)}"


def formato_fecha(valor: date) -> str:
    """Un día de la tienda: date(2026, 12, 2) -> "miércoles 02/12/2026"."""
    return f"{DIAS_SEMANA[valor.weekday()]} {valor:%d/%m/%Y}"


templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.globals.update(
    codigo_verificacion=CODIGO_VERIFICACION,
    nombre_negocio=NOMBRE_NEGOCIO,
    url_absoluta=url_absoluta,
)
templates.env.filters.update(
    lempiras=formato_lempiras,
    cantidad=formato_cantidad,
    fecha_hora=formato_fecha_hora,
    fecha=formato_fecha,
    hora=formato_hora,
)
