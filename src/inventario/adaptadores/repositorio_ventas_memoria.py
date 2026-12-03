"""Adaptador en memoria: implementa RepositorioVentas sin base de datos.

Imita a la función registrar_venta de PostgreSQL (migración 002) en lo esencial:
revisa TODO antes de cambiar algo (todo o nada), copia el precio del momento,
descuenta la existencia y asigna id y fecha.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

from inventario.adaptadores.repositorio_productos_memoria import RepositorioProductosEnMemoria
from inventario.dominio.venta import DetalleVenta, ItemVenta, Venta, validar_items_venta
from inventario.errores import ExistenciaInsuficienteError, ProductoNoEncontradoError


def _ahora() -> datetime:
    return datetime.now(UTC)


class RepositorioVentasEnMemoria:
    def __init__(
        self,
        productos: RepositorioProductosEnMemoria,
        reloj: Callable[[], datetime] = _ahora,
    ):
        self._productos = productos
        self._reloj = reloj
        self._ventas: dict[int, Venta] = {}

    def registrar(self, items: list[ItemVenta]) -> Venta:
        validar_items_venta(items)
        productos = [self._producto_con_existencia(item) for item in items]

        # Hasta aquí no se cambió nada: si algo fallaba, la venta no dejaba rastro
        detalles = []
        for item, producto in zip(items, productos, strict=True):
            self._productos.guardar(replace(producto, cantidad=producto.cantidad - item.cantidad))
            detalles.append(DetalleVenta(producto.id, item.cantidad, producto.precio))

        venta = Venta(tuple(detalles), id=len(self._ventas) + 1, fecha=self._reloj())
        self._ventas[venta.id] = venta
        return venta

    def buscar_por_id(self, venta_id: int) -> Venta | None:
        return self._ventas.get(venta_id)

    def listar_recientes(self, limite: int) -> list[Venta]:
        return sorted(self._ventas.values(), key=lambda v: (v.fecha, v.id), reverse=True)[:limite]

    def listar_entre(self, inicio: datetime, fin: datetime) -> list[Venta]:
        del_rango = [v for v in self._ventas.values() if inicio <= v.fecha < fin]
        return sorted(del_rango, key=lambda v: (v.fecha, v.id))

    def _producto_con_existencia(self, item: ItemVenta):
        producto = self._productos.buscar_por_id(item.producto_id)
        if producto is None:
            raise ProductoNoEncontradoError(f"El producto {item.producto_id} no existe")
        if producto.cantidad < item.cantidad:
            raise ExistenciaInsuficienteError(f'Stock insuficiente para "{producto.nombre}"')
        return producto
