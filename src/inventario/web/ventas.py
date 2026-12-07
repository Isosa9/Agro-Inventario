"""Páginas de ventas del portal: registrar, ver, eliminar y listar las ventas recientes.

Adaptador de entrada: convierte las filas del formulario (texto) en ItemVenta del
dominio, llama a los casos de uso y muestra el resultado.
"""

from dataclasses import dataclass
from itertools import zip_longest
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from inventario.casos_de_uso import ventas as casos
from inventario.casos_de_uso.productos import listar_productos
from inventario.dominio.venta import ItemVenta
from inventario.errores import ProductoNoEncontradoError, ValidacionError, VentaNoEncontradaError
from inventario.web.autenticacion import UsuarioSesion
from inventario.web.dependencias import Productos, UsuarioActual, Ventas, pagina_privada

router = APIRouter(prefix="/portal/ventas")

FILAS_INICIALES = 3
FILAS_MAXIMAS = 30
AGREGAR_FILA = "agregar_fila"

Lista = Annotated[list[str] | None, Form()]


@dataclass(frozen=True)
class FilaFormulario:
    """Lo que la persona escribió en una fila, tal cual, para volver a mostrarlo."""

    producto_id: str = ""
    cantidad: str = ""

    @property
    def vacia(self) -> bool:
        return not self.producto_id and not self.cantidad


def filas_desde_formulario(producto_ids: list[str], cantidades: list[str]) -> list[FilaFormulario]:
    return [
        FilaFormulario(producto_id.strip(), cantidad.strip())
        for producto_id, cantidad in zip_longest(producto_ids, cantidades, fillvalue="")
    ][:FILAS_MAXIMAS]


def items_desde_filas(filas: list[FilaFormulario]) -> list[ItemVenta]:
    """Las filas vacías se ignoran; una fila a medias es un error con su número."""
    items = []
    for numero, fila in enumerate(filas, start=1):
        if fila.vacia:
            continue
        if not fila.producto_id:
            raise ValidacionError(f"Fila {numero}: elige el producto")
        if not fila.cantidad:
            raise ValidacionError(f"Fila {numero}: escribe la cantidad")
        try:
            items.append(ItemVenta(int(fila.producto_id), fila.cantidad))
        except ValueError:
            raise ValidacionError(f"Fila {numero}: elige un producto de la lista") from None
        except ValidacionError as error:
            raise ValidacionError(f"Fila {numero}: {error}") from None
    if not items:
        raise ValidacionError("Agrega al menos un producto a la venta")
    return items


def _formulario(
    request: Request,
    usuario: UsuarioSesion,
    productos: Productos,
    filas: list[FilaFormulario],
    error: str | None = None,
) -> HTMLResponse:
    return pagina_privada(
        request,
        "venta_formulario.html",
        {
            "usuario": usuario,
            "productos": listar_productos(productos),  # solo con existencia: los que se venden
            "filas": filas,
            "puede_agregar": len(filas) < FILAS_MAXIMAS,
            "error": error,
        },
        status_code=422 if error else 200,
    )


def _nombres(productos: Productos) -> dict[int, str]:
    return {producto.id: producto.nombre for producto in productos.listar_todos()}


def _venta_o_404(ventas: Ventas, venta_id: int):
    try:
        return casos.obtener_venta(ventas, venta_id)
    except VentaNoEncontradaError:
        raise HTTPException(status_code=404) from None


@router.get("", response_class=HTMLResponse)
def lista(request: Request, usuario: UsuarioActual, ventas: Ventas, eliminada: int | None = None):
    return pagina_privada(
        request,
        "ventas_lista.html",
        {
            "usuario": usuario,
            "ventas": casos.listar_ventas_recientes(ventas),
            "eliminada": eliminada,
        },
    )


@router.get("/nueva", response_class=HTMLResponse)
def formulario_nuevo(request: Request, usuario: UsuarioActual, productos: Productos):
    return _formulario(request, usuario, productos, [FilaFormulario()] * FILAS_INICIALES)


@router.post("/nueva", response_class=HTMLResponse)
def registrar(
    request: Request,
    usuario: UsuarioActual,
    productos: Productos,
    ventas: Ventas,
    producto_id: Lista = None,
    cantidad: Lista = None,
    accion: Annotated[str, Form()] = "",
):
    filas = filas_desde_formulario(producto_id or [], cantidad or [])
    if accion == AGREGAR_FILA:
        # Sin JavaScript: se vuelve a mostrar el formulario con una fila más y lo ya escrito
        return _formulario(request, usuario, productos, [*filas, FilaFormulario()][:FILAS_MAXIMAS])
    try:
        venta = casos.registrar_venta(ventas, productos, items_desde_filas(filas))
    except (ValidacionError, ProductoNoEncontradoError) as error:
        return _formulario(request, usuario, productos, filas, error=str(error))
    # POST -> redirección -> GET: recargar la página del recibo no registra la venta otra vez
    return RedirectResponse(f"/portal/ventas/{venta.id}?registrada=1", status_code=303)


@router.get("/{venta_id}", response_class=HTMLResponse)
def detalle(
    request: Request,
    venta_id: int,
    usuario: UsuarioActual,
    ventas: Ventas,
    productos: Productos,
    registrada: bool = False,
):
    return pagina_privada(
        request,
        "venta_detalle.html",
        {
            "usuario": usuario,
            "venta": _venta_o_404(ventas, venta_id),
            "nombres": _nombres(productos),
            "registrada": registrada,
        },
    )


@router.get("/{venta_id}/eliminar", response_class=HTMLResponse)
def confirmar_eliminacion(
    request: Request, venta_id: int, usuario: UsuarioActual, ventas: Ventas, productos: Productos
):
    """Antes de borrar se muestra qué se va a eliminar y qué vuelve al inventario."""
    return pagina_privada(
        request,
        "venta_eliminar.html",
        {
            "usuario": usuario,
            "venta": _venta_o_404(ventas, venta_id),
            "nombres": _nombres(productos),
        },
    )


@router.post("/{venta_id}/eliminar")
def eliminar(venta_id: int, _: UsuarioActual, ventas: Ventas):
    try:
        casos.eliminar_venta(ventas, venta_id)
    except VentaNoEncontradaError:
        raise HTTPException(status_code=404) from None
    return RedirectResponse(f"/portal/ventas?eliminada={venta_id}", status_code=303)
