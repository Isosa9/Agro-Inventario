"""Páginas de reportes del portal: ventas de un día y resumen de un período.

Adaptador de entrada: lee las fechas de la URL (?dia=2026-12-02), llama a los casos
de uso y muestra el resultado. Son páginas GET: se pueden guardar o compartir el enlace.
"""

from datetime import date, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from inventario.casos_de_uso.reportes import reporte_del_dia, reporte_del_periodo
from inventario.errores import ValidacionError
from inventario.web.dependencias import Hoy, Productos, UsuarioActual, Ventas, pagina_privada

router = APIRouter(prefix="/portal/reportes")


def leer_fecha(texto: str | None, por_defecto: date, campo: str) -> date:
    """El calendario del navegador envía AAAA-MM-DD; vacío usa el valor por defecto."""
    if not texto:
        return por_defecto
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ValidacionError(f"La {campo} no es válida") from None


def atajos_de_periodo(hoy: date) -> list[tuple[str, date, date]]:
    fin_mes_anterior = hoy.replace(day=1) - timedelta(days=1)
    return [
        ("Últimos 7 días", hoy - timedelta(days=6), hoy),
        ("Este mes", hoy.replace(day=1), hoy),
        ("Mes anterior", fin_mes_anterior.replace(day=1), fin_mes_anterior),
    ]


@router.get("", response_class=HTMLResponse)
def dia(
    request: Request, usuario: UsuarioActual, ventas: Ventas, hoy: Hoy, dia: str | None = None
):
    contexto = {"usuario": usuario, "hoy": hoy, "reporte": None, "error": None}
    try:
        elegido = leer_fecha(dia, hoy, "fecha")
        contexto["reporte"] = reporte_del_dia(ventas, elegido)
        contexto["anterior"] = elegido - timedelta(days=1)
        contexto["siguiente"] = elegido + timedelta(days=1) if elegido < hoy else None
    except ValidacionError as error:
        contexto["error"] = str(error)
    return pagina_privada(
        request, "reporte_dia.html", contexto, status_code=422 if contexto["error"] else 200
    )


@router.get("/periodo", response_class=HTMLResponse)
def periodo(
    request: Request,
    usuario: UsuarioActual,
    ventas: Ventas,
    productos: Productos,
    hoy: Hoy,
    desde: str | None = None,
    hasta: str | None = None,
):
    contexto = {
        "usuario": usuario,
        "hoy": hoy,
        "atajos": atajos_de_periodo(hoy),
        "desde": desde or hoy.replace(day=1).isoformat(),
        "hasta": hasta or hoy.isoformat(),
        "reporte": None,
        "error": None,
    }
    try:
        inicio = leer_fecha(desde, hoy.replace(day=1), "fecha inicial")
        fin = leer_fecha(hasta, hoy, "fecha final")
        contexto["reporte"] = reporte_del_periodo(ventas, productos, inicio, fin)
    except ValidacionError as error:
        contexto["error"] = str(error)
    return pagina_privada(
        request, "reporte_periodo.html", contexto, status_code=422 if contexto["error"] else 200
    )
