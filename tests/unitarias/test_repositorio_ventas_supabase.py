"""Adaptador de ventas de Supabase con un cliente simulado (sin internet)."""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from postgrest.exceptions import APIError

from inventario.adaptadores.repositorio_ventas_supabase import (
    RepositorioVentasSupabase,
    fila_a_venta,
    items_a_parametro,
)
from inventario.dominio.venta import ItemVenta
from inventario.errores import (
    ExistenciaInsuficienteError,
    ProductoNoEncontradoError,
    ValidacionError,
)

FILA = {
    "id": 15,
    "fecha": "2026-12-02T23:15:00.12345+00:00",  # PostgREST: microsegundos de largo variable
    "detalle_venta": [
        {"producto_id": 9, "cantidad": 1, "precio_unitario": 950},
        {"producto_id": 4, "cantidad": 2.5, "precio_unitario": 12.5},
    ],
}


def cliente_simulado(filas=(FILA,), venta_id=15):
    cliente = MagicMock()
    cliente.rpc.return_value.execute.return_value.data = venta_id
    consulta = cliente.table.return_value.select.return_value
    consulta.eq.return_value.execute.return_value.data = list(filas)
    consulta.order.return_value.order.return_value.limit.return_value.execute.return_value.data = (
        list(filas)
    )
    return cliente


def error_postgres(codigo, mensaje="mensaje de PostgreSQL"):
    return APIError({"code": codigo, "message": mensaje, "details": None, "hint": None})


# ---------- Traducción de datos ----------


def test_items_viajan_con_cantidad_como_texto_exacto():
    items = [ItemVenta(4, "2,5"), ItemVenta(9, "1")]

    assert items_a_parametro(items) == [
        {"producto_id": 4, "cantidad": "2.5"},
        {"producto_id": 9, "cantidad": "1"},
    ]


def test_fila_a_venta_convierte_numeros_y_fecha():
    venta = fila_a_venta(FILA)

    assert venta.id == 15
    assert venta.fecha == datetime(2026, 12, 2, 23, 15, 0, 123450, tzinfo=UTC)
    assert [d.producto_id for d in venta.detalles] == [4, 9]  # orden estable
    assert venta.detalles[0].cantidad == Decimal("2.5")
    assert venta.total == Decimal("981.25")


# ---------- Registrar ----------


def test_registrar_llama_a_la_funcion_atomica_y_devuelve_la_venta():
    cliente = cliente_simulado()

    venta = RepositorioVentasSupabase(cliente).registrar([ItemVenta(4, "2.5"), ItemVenta(9, 1)])

    cliente.rpc.assert_called_once_with(
        "registrar_venta",
        {"p_items": [{"producto_id": 4, "cantidad": "2.5"}, {"producto_id": 9, "cantidad": "1"}]},
    )
    cliente.table.return_value.select.return_value.eq.assert_called_once_with("id", 15)
    assert venta.id == 15


@pytest.mark.parametrize(
    "codigo, excepcion",
    [
        ("AG001", ValidacionError),
        ("AG002", ValidacionError),
        ("AG005", ValidacionError),
        ("AG003", ProductoNoEncontradoError),
        ("AG004", ExistenciaInsuficienteError),
    ],
)
def test_traduce_los_errores_de_registrar_venta(codigo, excepcion):
    cliente = cliente_simulado()
    cliente.rpc.return_value.execute.side_effect = error_postgres(codigo)

    with pytest.raises(excepcion):
        RepositorioVentasSupabase(cliente).registrar([ItemVenta(4, "1")])


def test_stock_insuficiente_en_la_base_explica_que_otra_venta_se_adelanto():
    cliente = cliente_simulado()
    cliente.rpc.return_value.execute.side_effect = error_postgres("AG004")

    with pytest.raises(ExistenciaInsuficienteError, match="existencia cambió"):
        RepositorioVentasSupabase(cliente).registrar([ItemVenta(4, "1")])


def test_errores_desconocidos_no_se_ocultan():
    cliente = cliente_simulado()
    cliente.rpc.return_value.execute.side_effect = error_postgres("57014")

    with pytest.raises(APIError):
        RepositorioVentasSupabase(cliente).registrar([ItemVenta(4, "1")])


# ---------- Consultar ----------


def test_buscar_por_id_inexistente_devuelve_none():
    assert RepositorioVentasSupabase(cliente_simulado(filas=())).buscar_por_id(99) is None


def test_listar_recientes_ordena_por_fecha_y_limita():
    cliente = cliente_simulado()

    ventas = RepositorioVentasSupabase(cliente).listar_recientes(20)

    consulta = cliente.table.return_value.select.return_value
    consulta.order.assert_called_once_with("fecha", desc=True)
    consulta.order.return_value.order.return_value.limit.assert_called_once_with(20)
    assert [v.id for v in ventas] == [15]
