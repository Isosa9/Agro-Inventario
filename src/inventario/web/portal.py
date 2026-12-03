"""Portal privado: resumen del inventario y lo vendido hoy. Solo se muestra con sesión válida.

Adaptador de entrada: recibe la petición HTTP, llama al caso de uso y muestra el resultado.
"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from inventario.casos_de_uso.reportes import reporte_del_dia
from inventario.casos_de_uso.resumen_inventario import obtener_resumen_inventario
from inventario.web.dependencias import Hoy, Productos, UsuarioActual, Ventas, pagina_privada

router = APIRouter()


@router.get("/portal", response_class=HTMLResponse)
def portal(
    request: Request, usuario: UsuarioActual, productos: Productos, ventas: Ventas, hoy: Hoy
):
    resumen = obtener_resumen_inventario(productos)
    return pagina_privada(
        request,
        "portal.html",
        {
            "usuario": usuario,
            "productos_disponibles": resumen.productos_disponibles,
            "productos_agotados": resumen.productos_agotados,
            "hoy": reporte_del_dia(ventas, hoy),
        },
    )
