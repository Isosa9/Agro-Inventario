"""Esquema demo (migración 006) contra Supabase real. Solo lectura.

Requiere haber ejecutado 006_esquema_demo.sql y agregado "demo" en
Project Settings → Data API → Exposed schemas.
"""

import pytest

from inventario.adaptadores.repositorio_productos_supabase import RepositorioProductosSupabase
from inventario.db.cliente import obtener_cliente_demo

pytestmark = pytest.mark.integracion

MARCA_DEMO = "(demo)"


@pytest.fixture
def cliente_demo(cliente):  # depende de "cliente" para omitirse si no hay .env
    return obtener_cliente_demo()


def test_el_demo_solo_tiene_productos_de_ejemplo(cliente_demo):
    productos = RepositorioProductosSupabase(cliente_demo).listar_todos()

    assert productos, "El esquema demo está vacío: ejecuta select demo.reiniciar_datos();"
    assert all(MARCA_DEMO in producto.nombre for producto in productos)


def test_los_datos_reales_no_se_mezclan_con_el_demo(cliente):
    productos = RepositorioProductosSupabase(cliente).listar_todos()

    assert not any(MARCA_DEMO in producto.nombre for producto in productos)
