"""Casos de uso de reportes: ventas de un día (RF-09), ingresos por día (RF-10)
y productos vendidos en un período (RF-11)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from inventario.dominio.puertos import RepositorioProductos, RepositorioVentas
from inventario.dominio.reportes import (
    IngresoDiario,
    ProductoVendido,
    ingresos_por_dia,
    productos_vendidos,
    rango_utc,
    total_vendido,
)
from inventario.dominio.venta import Venta


@dataclass(frozen=True)
class ReporteDia:
    dia: date
    ventas: list[Venta]
    total: Decimal

    @property
    def numero_ventas(self) -> int:
        return len(self.ventas)


@dataclass(frozen=True)
class FilaProductoVendido:
    """ProductoVendido del dominio con el nombre listo para mostrar."""

    nombre: str
    vendido: ProductoVendido


@dataclass(frozen=True)
class ReportePeriodo:
    desde: date
    hasta: date
    dias: list[IngresoDiario]
    productos: list[FilaProductoVendido]
    total: Decimal

    @property
    def numero_ventas(self) -> int:
        return sum(dia.numero_ventas for dia in self.dias)


def reporte_del_dia(ventas: RepositorioVentas, dia: date) -> ReporteDia:
    """RF-09 y RF-10: las ventas de un día de la tienda y el total vendido."""
    del_dia = ventas.listar_entre(*rango_utc(dia, dia))
    return ReporteDia(dia, del_dia, total_vendido(del_dia))


def reporte_del_periodo(
    ventas: RepositorioVentas, productos: RepositorioProductos, desde: date, hasta: date
) -> ReportePeriodo:
    """RF-10 y RF-11: ingresos de cada día y productos vendidos entre dos fechas (incluidas)."""
    del_periodo = ventas.listar_entre(*rango_utc(desde, hasta))
    nombres = {producto.id: producto.nombre for producto in productos.listar_todos()}
    filas = [
        FilaProductoVendido(nombres.get(v.producto_id, f"Producto {v.producto_id}"), v)
        for v in productos_vendidos(del_periodo)
    ]
    return ReportePeriodo(
        desde, hasta, ingresos_por_dia(del_periodo), filas, total_vendido(del_periodo)
    )
