"""Dependencias de FastAPI compartidas por las páginas privadas.

Aquí se eligen los adaptadores reales (Supabase). Las pruebas los reemplazan
con los adaptadores en memoria mediante app.dependency_overrides.
Todas dependen de usuario_requerido: sin sesión, ni siquiera se conectan a la base de datos.
"""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse

from inventario.adaptadores.repositorio_catalogos import RepositorioCatalogosSupabase
from inventario.adaptadores.repositorio_productos_supabase import RepositorioProductosSupabase
from inventario.adaptadores.repositorio_ventas_supabase import RepositorioVentasSupabase
from inventario.db.cliente import obtener_cliente
from inventario.dominio.puertos import (
    RepositorioCatalogos,
    RepositorioProductos,
    RepositorioVentas,
)
from inventario.dominio.reportes import dia_en_tienda
from inventario.web.autenticacion import UsuarioSesion
from inventario.web.plantillas import templates
from inventario.web.sesion import usuario_requerido

UsuarioActual = Annotated[UsuarioSesion, Depends(usuario_requerido)]


def repositorio_productos(_: UsuarioActual) -> RepositorioProductos:
    return RepositorioProductosSupabase(obtener_cliente())


def repositorio_catalogos(_: UsuarioActual) -> RepositorioCatalogos:
    return RepositorioCatalogosSupabase(obtener_cliente())


def repositorio_ventas(_: UsuarioActual) -> RepositorioVentas:
    return RepositorioVentasSupabase(obtener_cliente())


Productos = Annotated[RepositorioProductos, Depends(repositorio_productos)]
Catalogos = Annotated[RepositorioCatalogos, Depends(repositorio_catalogos)]
Ventas = Annotated[RepositorioVentas, Depends(repositorio_ventas)]


def fecha_de_hoy() -> date:
    """El día de hoy en Honduras. Es una dependencia para que las pruebas fijen la fecha."""
    return dia_en_tienda(datetime.now(UTC))


Hoy = Annotated[date, Depends(fecha_de_hoy)]


def pagina_privada(
    request: Request, plantilla: str, contexto: dict, status_code: int = 200
) -> HTMLResponse:
    """Respuesta de una página del portal: datos privados, nunca en caché."""
    respuesta = templates.TemplateResponse(request, plantilla, contexto, status_code=status_code)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta
