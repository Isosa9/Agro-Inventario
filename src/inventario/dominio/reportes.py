"""Reglas de los reportes: qué es "un día" de la tienda y cómo se suman las ventas.

Las fechas se guardan en UTC. La tienda vive en Honduras (UTC-6 todo el año, sin
horario de verano), así que una venta de las 7 p. m. del martes queda guardada como
miércoles 01:00 UTC. Estas funciones convierten los días de la tienda a rangos UTC
para que cada venta caiga en el día en que realmente se hizo.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal

from inventario.dominio.venta import Venta
from inventario.errores import ValidacionError

# Zona fija: no depende de la base de zonas horarias del servidor (Vercel no siempre la trae)
ZONA_TIENDA = timezone(timedelta(hours=-6), "CST")
DIAS_MAXIMOS_PERIODO = 366


def dia_en_tienda(momento: datetime) -> date:
    """El día de Honduras en que ocurrió un momento (guardado en UTC)."""
    return momento.astimezone(ZONA_TIENDA).date()


def rango_utc(desde: date, hasta: date) -> tuple[datetime, datetime]:
    """Días de la tienda [desde, hasta] (ambos incluidos) como rango UTC [inicio, fin)."""
    validar_periodo(desde, hasta)
    inicio = datetime.combine(desde, time.min, tzinfo=ZONA_TIENDA)
    fin = datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=ZONA_TIENDA)
    return inicio.astimezone(UTC), fin.astimezone(UTC)


def validar_periodo(desde: date, hasta: date) -> None:
    if desde > hasta:
        raise ValidacionError("La fecha inicial no puede ser posterior a la final")
    if (hasta - desde).days + 1 > DIAS_MAXIMOS_PERIODO:
        raise ValidacionError(f"El período no puede pasar de {DIAS_MAXIMOS_PERIODO} días")


def total_vendido(ventas: list[Venta]) -> Decimal:
    return sum((venta.total for venta in ventas), Decimal("0"))


@dataclass(frozen=True)
class IngresoDiario:
    """RF-10: lo que se vendió en un día de la tienda."""

    dia: date
    numero_ventas: int
    total: Decimal


@dataclass(frozen=True)
class ProductoVendido:
    """RF-11: cuánto se vendió de un producto en un período y cuánto dejó."""

    producto_id: int
    cantidad: Decimal
    ingresos: Decimal


def ingresos_por_dia(ventas: list[Venta]) -> list[IngresoDiario]:
    """Un renglón por cada día con ventas, del más antiguo al más reciente."""
    por_dia: dict[date, list[Venta]] = defaultdict(list)
    for venta in ventas:
        por_dia[dia_en_tienda(venta.fecha)].append(venta)
    return [
        IngresoDiario(dia, len(del_dia), total_vendido(del_dia))
        for dia, del_dia in sorted(por_dia.items())
    ]


def productos_vendidos(ventas: list[Venta]) -> list[ProductoVendido]:
    """Suma cantidades e ingresos por producto; primero los que más dejaron.

    Se ordena por lempiras y no por cantidad: 10 lb de concentrado y 10 frascos
    no se pueden comparar, pero el dinero sí.
    """
    cantidades: dict[int, Decimal] = defaultdict(Decimal)
    ingresos: dict[int, Decimal] = defaultdict(Decimal)
    for venta in ventas:
        for detalle in venta.detalles:
            cantidades[detalle.producto_id] += detalle.cantidad
            ingresos[detalle.producto_id] += detalle.subtotal
    filas = [ProductoVendido(pid, cantidades[pid], ingresos[pid]) for pid in cantidades]
    return sorted(filas, key=lambda f: (-f.ingresos, -f.cantidad, f.producto_id))
