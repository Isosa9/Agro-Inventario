"""Pruebas de db/cliente.py sin conectarse a Supabase."""

import pytest

from inventario.config import Configuracion
from inventario.db import cliente


@pytest.fixture
def llamadas(monkeypatch):
    registro = []
    monkeypatch.setattr(
        cliente,
        "cargar_configuracion",
        lambda: Configuracion("https://ejemplo.supabase.co", "clave"),
    )
    monkeypatch.setattr(
        cliente,
        "create_client",
        lambda url, key, options: registro.append((url, key, options.schema)),
    )
    return registro


def test_crear_cliente_usa_la_configuracion_y_el_esquema_real(llamadas):
    cliente.crear_cliente()

    assert llamadas == [("https://ejemplo.supabase.co", "clave", "public")]


def test_cliente_demo_consulta_el_esquema_demo(llamadas):
    cliente.obtener_cliente_demo.cache_clear()
    try:
        cliente.obtener_cliente_demo()
    finally:
        cliente.obtener_cliente_demo.cache_clear()

    assert llamadas == [("https://ejemplo.supabase.co", "clave", "demo")]


@pytest.mark.parametrize("obtener", [cliente.obtener_cliente, cliente.obtener_cliente_demo])
def test_los_clientes_se_reutilizan_y_son_distintos(monkeypatch, obtener):
    cliente.obtener_cliente.cache_clear()
    cliente.obtener_cliente_demo.cache_clear()
    monkeypatch.setattr(cliente, "crear_cliente", lambda esquema="public": object())

    try:
        assert obtener() is obtener()
        assert cliente.obtener_cliente() is not cliente.obtener_cliente_demo()
    finally:
        cliente.obtener_cliente.cache_clear()
        cliente.obtener_cliente_demo.cache_clear()
