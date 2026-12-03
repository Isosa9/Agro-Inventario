"""Reglas de reportes (dominio) y casos de uso, con repositorios en memoria."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from inventario.adaptadores.repositorio_productos_memoria import RepositorioProductosEnMemoria
from inventario.adaptadores.repositorio_ventas_memoria import RepositorioVentasEnMemoria
from inventario.casos_de_uso.reportes import reporte_del_dia, reporte_del_periodo
from inventario.dominio.producto import Producto
from inventario.dominio.reportes import (
    dia_en_tienda,
    ingresos_por_dia,
    productos_vendidos,
    rango_utc,
    total_vendido,
    validar_periodo,
)
from inventario.dominio.venta import DetalleVenta, ItemVenta, Venta
from inventario.errores import ValidacionError

CONCENTRADO, CATOSAL, PARAQUAT = 1, 2, 3


def utc(dia, hora, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=UTC)


def venta(fecha, *detalles):
    return Venta(
        tuple(DetalleVenta(pid, cant, precio) for pid, cant, precio in detalles), fecha=fecha
    )


# ---------- Qué es "un día" de la tienda ----------


@pytest.mark.parametrize(
    "momento, dia",
    [
        (utc(2, 6, 0), date(2026, 12, 2)),  # 12:00 a. m. en Honduras: empieza el día 2
        (utc(2, 5, 59), date(2026, 12, 1)),  # 11:59 p. m. del día 1
        (utc(3, 1, 45), date(2026, 12, 2)),  # 7:45 p. m. del día 2, aunque en UTC ya es día 3
    ],
)
def test_dia_en_tienda_usa_la_hora_de_honduras(momento, dia):
    assert dia_en_tienda(momento) == dia


def test_rango_de_un_dia_va_de_medianoche_a_medianoche_de_honduras():
    assert rango_utc(date(2026, 12, 2), date(2026, 12, 2)) == (utc(2, 6), utc(3, 6))


def test_rango_de_un_periodo_incluye_ambos_dias():
    assert rango_utc(date(2026, 12, 1), date(2026, 12, 31)) == (
        utc(1, 6),
        datetime(2027, 1, 1, 6, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    "desde, hasta, mensaje",
    [
        (date(2026, 12, 5), date(2026, 12, 1), "posterior"),
        (date(2025, 1, 1), date(2026, 12, 1), "366 días"),
    ],
)
def test_periodos_invalidos(desde, hasta, mensaje):
    with pytest.raises(ValidacionError, match=mensaje):
        validar_periodo(desde, hasta)


def test_un_anio_completo_si_se_permite():
    validar_periodo(date(2026, 1, 1), date(2026, 12, 31))


# ---------- Sumas (con Decimal, sin errores de redondeo) ----------


def test_total_vendido_sin_ventas_es_cero():
    assert total_vendido([]) == Decimal("0")


def test_total_vendido_suma_exacto():
    ventas = [venta(utc(2, 15), (1, "0.1", "0.10"))] * 3 + [venta(utc(2, 16), (2, "1", "0.70"))]

    assert total_vendido(ventas) == Decimal("0.73")


def test_ingresos_por_dia_agrupa_por_dia_de_honduras():
    ventas = [
        venta(utc(2, 1, 45), (CATOSAL, "1", "950")),  # 7:45 p. m. del día 1
        venta(utc(2, 15), (CONCENTRADO, "2", "12.50")),
        venta(utc(3, 1), (CONCENTRADO, "1", "12.50")),  # 7:00 p. m. del día 2
    ]

    dias = ingresos_por_dia(ventas)

    assert [(d.dia.day, d.numero_ventas, d.total) for d in dias] == [
        (1, 1, Decimal("950")),
        (2, 2, Decimal("37.50")),
    ]


def test_productos_vendidos_suma_cantidades_y_ordena_por_ingresos():
    ventas = [
        venta(utc(2, 15), (CONCENTRADO, "10", "12.50"), (PARAQUAT, "1", "150")),
        venta(utc(2, 16), (CONCENTRADO, "2.5", "13.00"), (CATOSAL, "1", "950")),
    ]

    filas = productos_vendidos(ventas)

    assert [(f.producto_id, f.cantidad, f.ingresos) for f in filas] == [
        (CATOSAL, Decimal("1"), Decimal("950")),
        (CONCENTRADO, Decimal("12.5"), Decimal("157.50")),  # precios distintos se respetan
        (PARAQUAT, Decimal("1"), Decimal("150")),
    ]


# ---------- Casos de uso ----------


@pytest.fixture
def productos():
    return RepositorioProductosEnMemoria(
        [
            Producto("Concentrado de cerdo", "12.50", "500", categoria_id=1, unidad_medida_id=1),
            Producto("Catosal 100 ml", "950", "20", categoria_id=1, unidad_medida_id=5),
        ]
    )


@pytest.fixture
def ventas(productos):
    momentos = iter([utc(1, 15), utc(2, 14), utc(3, 1, 45), utc(3, 15)])
    repositorio = RepositorioVentasEnMemoria(productos, reloj=lambda: next(momentos))
    repositorio.registrar([ItemVenta(CONCENTRADO, "10")])  # día 1: L 125
    repositorio.registrar([ItemVenta(CATOSAL, "1")])  # día 2: L 950
    repositorio.registrar([ItemVenta(CONCENTRADO, "2"), ItemVenta(CATOSAL, "1")])  # día 2: L 975
    repositorio.registrar([ItemVenta(CATOSAL, "2")])  # día 3: L 1900
    return repositorio


def test_reporte_del_dia_solo_trae_ventas_de_ese_dia(ventas):
    reporte = reporte_del_dia(ventas, date(2026, 12, 2))

    assert [v.id for v in reporte.ventas] == [2, 3]
    assert reporte.numero_ventas == 2
    assert reporte.total == Decimal("1925")


def test_reporte_de_un_dia_sin_ventas(ventas):
    reporte = reporte_del_dia(ventas, date(2026, 12, 10))

    assert reporte.ventas == []
    assert reporte.total == Decimal("0")


def test_reporte_del_periodo(ventas, productos):
    reporte = reporte_del_periodo(ventas, productos, date(2026, 12, 1), date(2026, 12, 2))

    assert reporte.total == Decimal("2050")
    assert reporte.numero_ventas == 3
    assert [(d.dia.day, d.total) for d in reporte.dias] == [
        (1, Decimal("125")),
        (2, Decimal("1925")),
    ]
    assert [(f.nombre, f.vendido.cantidad) for f in reporte.productos] == [
        ("Catosal 100 ml", Decimal("2")),
        ("Concentrado de cerdo", Decimal("12")),
    ]


def test_reporte_del_periodo_nombra_productos_borrados(ventas, productos):
    vacio = RepositorioProductosEnMemoria()

    reporte = reporte_del_periodo(ventas, vacio, date(2026, 12, 3), date(2026, 12, 3))

    assert reporte.productos[0].nombre == "Producto 2"


def test_reporte_del_periodo_valida_fechas(ventas, productos):
    with pytest.raises(ValidacionError):
        reporte_del_periodo(ventas, productos, date(2026, 12, 3), date(2026, 12, 1))
