"""Casos de uso de ventas con los repositorios en memoria (sin Supabase)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from inventario.adaptadores.repositorio_productos_memoria import RepositorioProductosEnMemoria
from inventario.adaptadores.repositorio_ventas_memoria import RepositorioVentasEnMemoria
from inventario.casos_de_uso import ventas as casos
from inventario.dominio.producto import Producto
from inventario.dominio.venta import ItemVenta
from inventario.errores import (
    ExistenciaInsuficienteError,
    ProductoNoEncontradoError,
    ValidacionError,
    VentaNoEncontradaError,
)

CONCENTRADO, CATOSAL, LIMA = 1, 2, 3


@pytest.fixture
def productos():
    return RepositorioProductosEnMemoria(
        [
            Producto("Concentrado de cerdo", "12.50", "100", categoria_id=1, unidad_medida_id=1),
            Producto("Catosal 100 ml", "950", "2", categoria_id=1, unidad_medida_id=5),
            Producto("Lima triangular", "65", "0", categoria_id=2, unidad_medida_id=5),
        ]
    )


@pytest.fixture
def ventas(productos):
    return RepositorioVentasEnMemoria(productos)


def existencia(productos, producto_id):
    return productos.buscar_por_id(producto_id).cantidad


# ---------- Registrar (RF-05 a RF-08) ----------


def test_registra_venta_de_varios_productos_y_calcula_el_total(ventas, productos):
    venta = casos.registrar_venta(
        ventas, productos, [ItemVenta(CONCENTRADO, "2,5"), ItemVenta(CATOSAL, "1")]
    )

    assert venta.id == 1
    assert venta.fecha is not None
    assert venta.total == Decimal("981.25")  # 2.5 x 12.50 + 1 x 950


def test_descuenta_la_existencia_vendida(ventas, productos):
    casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "2.5")])

    assert existencia(productos, CONCENTRADO) == Decimal("97.5")


def test_permite_vender_toda_la_existencia(ventas, productos):
    casos.registrar_venta(ventas, productos, [ItemVenta(CATOSAL, "2")])

    assert productos.buscar_por_id(CATOSAL).esta_agotado


def test_guarda_el_precio_del_momento_de_la_venta(ventas, productos):
    venta = casos.registrar_venta(ventas, productos, [ItemVenta(CATOSAL, "1")])
    catosal = productos.buscar_por_id(CATOSAL)
    productos.guardar(Producto("Catosal 100 ml", "1000", catosal.cantidad, 1, 5, id=CATOSAL))

    guardada = casos.obtener_venta(ventas, venta.id)

    assert guardada.detalles[0].precio_unitario == Decimal("950")


def test_rechaza_vender_mas_de_lo_que_hay_con_mensaje_claro(ventas, productos):
    with pytest.raises(ExistenciaInsuficienteError, match='"Catosal 100 ml": quedan 2 .* 5'):
        casos.registrar_venta(ventas, productos, [ItemVenta(CATOSAL, "5")])


def test_si_un_producto_no_alcanza_no_se_descuenta_ninguno(ventas, productos):
    # RF-07: la venta completa se rechaza (todo o nada)
    with pytest.raises(ExistenciaInsuficienteError):
        casos.registrar_venta(
            ventas, productos, [ItemVenta(CONCENTRADO, "10"), ItemVenta(LIMA, "1")]
        )

    assert existencia(productos, CONCENTRADO) == Decimal("100")
    assert casos.listar_ventas_recientes(ventas) == []


def test_rechaza_producto_que_no_existe(ventas, productos):
    with pytest.raises(ProductoNoEncontradoError):
        casos.registrar_venta(ventas, productos, [ItemVenta(99, "1")])


@pytest.mark.parametrize(
    "items, mensaje",
    [
        ([], "al menos un producto"),
        ([ItemVenta(CATOSAL, "1"), ItemVenta(CATOSAL, "1")], "repetidos"),
    ],
)
def test_rechaza_ventas_invalidas(ventas, productos, items, mensaje):
    with pytest.raises(ValidacionError, match=mensaje):
        casos.registrar_venta(ventas, productos, items)


# ---------- Consultar ----------


def test_obtener_venta_inexistente(ventas):
    with pytest.raises(VentaNoEncontradaError):
        casos.obtener_venta(ventas, 1)


def test_ventas_recientes_de_la_mas_nueva_a_la_mas_antigua(productos):
    horas = iter(datetime(2026, 12, 2, 14, tzinfo=UTC) + timedelta(hours=h) for h in range(3))
    ventas = RepositorioVentasEnMemoria(productos, reloj=lambda: next(horas))
    for _ in range(3):
        casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "1")])

    assert [v.id for v in casos.listar_ventas_recientes(ventas)] == [3, 2, 1]


def test_ventas_recientes_respeta_el_limite(ventas, productos, monkeypatch):
    monkeypatch.setattr(casos, "VENTAS_RECIENTES", 2)
    for _ in range(3):
        casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "1")])

    assert len(casos.listar_ventas_recientes(ventas)) == 2


# ---------- El repositorio en memoria cumple el mismo contrato que la base de datos ----------


def test_repositorio_en_memoria_tambien_protege_la_existencia(ventas, productos):
    # Aunque alguien lo llame sin pasar por el caso de uso, no vende de más
    with pytest.raises(ExistenciaInsuficienteError):
        ventas.registrar([ItemVenta(CATOSAL, "3")])
    with pytest.raises(ProductoNoEncontradoError):
        ventas.registrar([ItemVenta(99, "1")])

    assert existencia(productos, CATOSAL) == Decimal("2")


# ---------- Eliminar ----------


def test_eliminar_venta_devuelve_la_existencia_y_la_borra(ventas, productos):
    venta = casos.registrar_venta(
        ventas, productos, [ItemVenta(CONCENTRADO, "2.5"), ItemVenta(CATOSAL, "2")]
    )

    casos.eliminar_venta(ventas, venta.id)

    assert existencia(productos, CONCENTRADO) == Decimal("100")
    assert existencia(productos, CATOSAL) == Decimal("2")
    assert casos.listar_ventas_recientes(ventas) == []
    with pytest.raises(VentaNoEncontradaError):
        casos.obtener_venta(ventas, venta.id)


def test_eliminar_solo_afecta_a_esa_venta(ventas, productos):
    primera = casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "10")])
    segunda = casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "5")])

    casos.eliminar_venta(ventas, primera.id)

    assert existencia(productos, CONCENTRADO) == Decimal("95")
    assert [v.id for v in casos.listar_ventas_recientes(ventas)] == [segunda.id]


def test_eliminar_venta_inexistente_o_ya_eliminada(ventas, productos):
    venta = casos.registrar_venta(ventas, productos, [ItemVenta(CATOSAL, "1")])
    casos.eliminar_venta(ventas, venta.id)

    with pytest.raises(VentaNoEncontradaError):
        casos.eliminar_venta(ventas, venta.id)  # no devuelve la existencia dos veces
    assert existencia(productos, CATOSAL) == Decimal("2")


def test_los_ids_no_se_reutilizan_tras_eliminar(ventas, productos):
    primera = casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "1")])
    casos.eliminar_venta(ventas, primera.id)

    nueva = casos.registrar_venta(ventas, productos, [ItemVenta(CONCENTRADO, "1")])

    assert nueva.id == primera.id + 1  # como en PostgreSQL
