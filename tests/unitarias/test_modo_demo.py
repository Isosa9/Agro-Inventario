"""El usuario demo usa el esquema "demo"; la dueña, los datos reales. Nunca se cruzan."""

import pytest
from fastapi.testclient import TestClient

from inventario.adaptadores.repositorio_productos_memoria import RepositorioProductosEnMemoria
from inventario.adaptadores.repositorio_ventas_memoria import RepositorioVentasEnMemoria
from inventario.web import autenticacion, dependencias
from inventario.web.app import app
from inventario.web.autenticacion import UsuarioSesion
from inventario.web.dependencias import repositorio_productos, repositorio_ventas
from inventario.web.sesion import COOKIE_SESION

DUENA = UsuarioSesion("duena@agro.com", "Duena")
DEMO = UsuarioSesion("demo@example.com", "Demo", demo=True)


@pytest.fixture
def clientes(monkeypatch):
    real, demo = object(), object()
    monkeypatch.setattr(dependencias, "obtener_cliente", lambda: real)
    monkeypatch.setattr(dependencias, "obtener_cliente_demo", lambda: demo)
    return real, demo


def test_la_duena_usa_los_datos_reales(clientes):
    real, _ = clientes

    assert dependencias.cliente_para(DUENA) is real


def test_el_usuario_demo_usa_el_esquema_demo(clientes):
    _, demo = clientes

    assert dependencias.cliente_para(DEMO) is demo


@pytest.mark.parametrize(
    "fabrica",
    [
        dependencias.repositorio_productos,
        dependencias.repositorio_catalogos,
        dependencias.repositorio_ventas,
    ],
)
def test_todos_los_repositorios_respetan_el_modo_demo(clientes, fabrica):
    real, demo = clientes

    assert fabrica(DUENA)._cliente is real
    assert fabrica(DEMO)._cliente is demo


# ---------- Aviso en pantalla ----------


@pytest.fixture
def navegador(monkeypatch):
    productos = RepositorioProductosEnMemoria()
    ventas = RepositorioVentasEnMemoria(productos)
    app.dependency_overrides[repositorio_productos] = lambda: productos
    app.dependency_overrides[repositorio_ventas] = lambda: ventas
    usuarios = {"token-duena": DUENA, "token-demo": DEMO}
    monkeypatch.setattr(autenticacion, "usuario_del_token", usuarios.get)
    cliente = TestClient(app, base_url="https://testserver", follow_redirects=False)
    yield cliente
    app.dependency_overrides.clear()


def test_el_usuario_demo_ve_el_aviso_de_datos_de_ejemplo(navegador):
    navegador.cookies.set(COOKIE_SESION, "token-demo")

    assert "Modo demo" in navegador.get("/portal").text


def test_la_duena_no_ve_el_aviso(navegador):
    navegador.cookies.set(COOKIE_SESION, "token-duena")

    assert "Modo demo" not in navegador.get("/portal").text
