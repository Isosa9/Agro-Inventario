"""Función registrar_venta contra la base real, SIN modificar el inventario.

Solo se prueban ventas que la base debe RECHAZAR. Al fallar, PostgreSQL deshace la
transacción completa (también la fila de venta que alcanzó a insertar), así que el
inventario de la tienda queda igual. Lo único que avanza es el contador de ids de venta.
El camino feliz se prueba con el repositorio en memoria y con el cliente simulado.
"""

from decimal import Decimal

import pytest

from inventario.adaptadores.repositorio_productos_supabase import RepositorioProductosSupabase
from inventario.adaptadores.repositorio_ventas_supabase import RepositorioVentasSupabase
from inventario.dominio.venta import ItemVenta
from inventario.errores import (
    ExistenciaInsuficienteError,
    ProductoNoEncontradoError,
    VentaNoEncontradaError,
)

pytestmark = pytest.mark.integracion

ID_QUE_NO_EXISTE = 999_999_999


@pytest.fixture
def ventas(cliente):
    return RepositorioVentasSupabase(cliente)


@pytest.fixture
def producto_real(cliente):
    return RepositorioProductosSupabase(cliente).listar_todos()[0]


def test_vender_mas_de_la_existencia_se_rechaza_y_no_cambia_nada(cliente, ventas, producto_real):
    pedido = producto_real.cantidad + Decimal("1000")

    with pytest.raises(ExistenciaInsuficienteError):
        ventas.registrar([ItemVenta(producto_real.id, pedido)])

    despues = RepositorioProductosSupabase(cliente).buscar_por_id(producto_real.id)
    assert despues.cantidad == producto_real.cantidad


def test_producto_inexistente_deshace_toda_la_venta(cliente, ventas, producto_real):
    # El producto real es válido, pero el segundo no existe: no se descuenta nada
    items = [ItemVenta(producto_real.id, "0.001"), ItemVenta(ID_QUE_NO_EXISTE, "1")]

    with pytest.raises((ProductoNoEncontradoError, ExistenciaInsuficienteError)):
        ventas.registrar(items)

    despues = RepositorioProductosSupabase(cliente).buscar_por_id(producto_real.id)
    assert despues.cantidad == producto_real.cantidad


def test_listar_recientes_lee_ventas_reales(ventas):
    # Si hay ventas, cada fila real cumple las reglas del dominio (si no, fallaría al convertir)
    recientes = ventas.listar_recientes(5)

    assert len(recientes) <= 5
    assert all(venta.total > 0 for venta in recientes)


def test_eliminar_venta_inexistente_no_cambia_nada(ventas):
    # Requiere la migración 005. Una venta que no existe no se puede eliminar.
    with pytest.raises(VentaNoEncontradaError):
        ventas.eliminar(ID_QUE_NO_EXISTE)
