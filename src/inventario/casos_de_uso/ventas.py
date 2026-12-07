"""Casos de uso de ventas: registrar una venta, verla y listar las recientes (RF-05 a RF-08)."""

from inventario.dominio.puertos import RepositorioProductos, RepositorioVentas
from inventario.dominio.reglas import cantidad_legible
from inventario.dominio.venta import ItemVenta, Venta, validar_items_venta
from inventario.errores import (
    ExistenciaInsuficienteError,
    ProductoNoEncontradoError,
    VentaNoEncontradaError,
)

VENTAS_RECIENTES = 20


def registrar_venta(
    ventas: RepositorioVentas, productos: RepositorioProductos, items: list[ItemVenta]
) -> Venta:
    """RF-05 a RF-08: registra una venta de uno o varios productos y descuenta la existencia.

    Antes revisa la existencia para dar un mensaje claro con el nombre del producto.
    La base de datos vuelve a revisarla dentro de la transacción (FOR UPDATE): si dos
    ventas llegan al mismo tiempo, es ella la que garantiza no vender de más.
    """
    validar_items_venta(items)
    por_id = {producto.id: producto for producto in productos.listar_todos()}
    for item in items:
        producto = por_id.get(item.producto_id)
        if producto is None:
            raise ProductoNoEncontradoError("Uno de los productos elegidos ya no existe")
        if item.cantidad > producto.cantidad:
            raise ExistenciaInsuficienteError(
                f'No hay suficiente "{producto.nombre}": quedan '
                f"{cantidad_legible(producto.cantidad)} y se quieren vender "
                f"{cantidad_legible(item.cantidad)}"
            )
    return ventas.registrar(items)


def obtener_venta(ventas: RepositorioVentas, venta_id: int) -> Venta:
    venta = ventas.buscar_por_id(venta_id)
    if venta is None:
        raise VentaNoEncontradaError(f"No existe la venta {venta_id}")
    return venta


def eliminar_venta(ventas: RepositorioVentas, venta_id: int) -> None:
    """Elimina una venta ya registrada (por ejemplo, por un error al cobrar).

    Lo vendido vuelve al inventario y la venta deja de contar en los reportes.
    """
    ventas.eliminar(venta_id)


def listar_ventas_recientes(ventas: RepositorioVentas) -> list[Venta]:
    """Las últimas ventas, de la más nueva a la más antigua (los reportes por día son RF-09)."""
    return ventas.listar_recientes(VENTAS_RECIENTES)
