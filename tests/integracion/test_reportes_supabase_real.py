"""Reportes contra la base real. Solo lectura: no modifica nada."""

from datetime import UTC, date, datetime, timedelta

import pytest

from inventario.adaptadores.repositorio_productos_supabase import RepositorioProductosSupabase
from inventario.adaptadores.repositorio_ventas_supabase import RepositorioVentasSupabase
from inventario.casos_de_uso.reportes import reporte_del_dia, reporte_del_periodo
from inventario.dominio.reportes import dia_en_tienda, rango_utc

pytestmark = pytest.mark.integracion


@pytest.fixture
def ventas(cliente):
    return RepositorioVentasSupabase(cliente)


@pytest.fixture
def hoy():
    return dia_en_tienda(datetime.now(UTC))


def test_listar_entre_respeta_el_rango_en_la_base_real(ventas, hoy):
    inicio, fin = rango_utc(hoy - timedelta(days=30), hoy)

    del_rango = ventas.listar_entre(inicio, fin)

    assert all(inicio <= venta.fecha < fin for venta in del_rango)
    assert [v.fecha for v in del_rango] == sorted(v.fecha for v in del_rango)


def test_reporte_del_periodo_cuadra_con_los_dias(cliente, ventas, hoy):
    productos = RepositorioProductosSupabase(cliente)

    reporte = reporte_del_periodo(ventas, productos, hoy - timedelta(days=30), hoy)

    # Lo vendido por día y lo vendido por producto deben sumar lo mismo
    assert sum(d.total for d in reporte.dias) == reporte.total
    assert sum(f.vendido.ingresos for f in reporte.productos) == reporte.total


def test_reporte_de_un_dia_futuro_esta_vacio(ventas, hoy):
    assert reporte_del_dia(ventas, hoy + timedelta(days=1)).ventas == []


def test_reporte_de_un_dia_antiguo_no_falla(ventas):
    assert reporte_del_dia(ventas, date(2020, 1, 1)).total == 0
