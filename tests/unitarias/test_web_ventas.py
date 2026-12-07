"""Páginas de ventas del portal, con adaptadores en memoria (sin Supabase)."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from inventario.adaptadores.repositorio_productos_memoria import RepositorioProductosEnMemoria
from inventario.adaptadores.repositorio_ventas_memoria import RepositorioVentasEnMemoria
from inventario.dominio.producto import Producto
from inventario.web import autenticacion
from inventario.web import ventas as rutas
from inventario.web.app import app
from inventario.web.dependencias import repositorio_productos, repositorio_ventas
from inventario.web.plantillas import formato_fecha_hora
from inventario.web.sesion import COOKIE_SESION

TOKEN = "token-valido"
MEDIODIA_HONDURAS = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)  # 12:00 p. m. en UTC-6


@pytest.fixture
def productos():
    return RepositorioProductosEnMemoria(
        [
            Producto("Catosal 100 ml", "950", "2", categoria_id=1, unidad_medida_id=5),
            Producto("Concentrado de cerdo", "12.50", "100", categoria_id=2, unidad_medida_id=1),
            Producto("Lima triangular", "65", "0", categoria_id=2, unidad_medida_id=5),
        ]
    )


@pytest.fixture
def ventas(productos):
    return RepositorioVentasEnMemoria(productos, reloj=lambda: MEDIODIA_HONDURAS)


@pytest.fixture
def navegador(productos, ventas, monkeypatch):
    app.dependency_overrides[repositorio_productos] = lambda: productos
    app.dependency_overrides[repositorio_ventas] = lambda: ventas
    monkeypatch.setattr(
        autenticacion,
        "usuario_del_token",
        lambda t: autenticacion.UsuarioSesion("duena@agro.com", "Duena") if t == TOKEN else None,
    )
    cliente = TestClient(app, base_url="https://testserver", follow_redirects=False)
    cliente.cookies.set(COOKIE_SESION, TOKEN)
    yield cliente
    app.dependency_overrides.clear()


def venta(*filas, accion="registrar"):
    """Datos del formulario: venta(("2", "1"), ("1", "")) -> dos filas."""
    return {
        "producto_id": [producto for producto, _ in filas],
        "cantidad": [cantidad for _, cantidad in filas],
        "accion": accion,
    }


# ---------- Seguridad ----------


@pytest.mark.parametrize(
    "metodo, ruta",
    [
        ("get", "/portal/ventas"),
        ("get", "/portal/ventas/nueva"),
        ("post", "/portal/ventas/nueva"),
        ("get", "/portal/ventas/1"),
    ],
)
def test_todas_las_paginas_exigen_sesion(navegador, productos, ventas, metodo, ruta):
    navegador.cookies.clear()

    if metodo == "post":
        respuesta = navegador.post(ruta, data=venta(("1", "1")))
    else:
        respuesta = navegador.get(ruta)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/login"
    assert productos.buscar_por_id(1).cantidad == Decimal("2")  # nada se vendió


# ---------- Formulario ----------


def test_formulario_muestra_productos_con_precio_y_existencia(navegador):
    respuesta = navegador.get("/portal/ventas/nueva")

    assert respuesta.status_code == 200
    assert respuesta.headers["cache-control"] == "no-store"
    assert respuesta.text.count('name="producto_id"') == rutas.FILAS_INICIALES
    assert "Catosal 100 ml · L 950.00 · quedan 2" in respuesta.text
    assert "data-un-solo-envio" in respuesta.text


def test_productos_agotados_no_aparecen_para_vender(navegador):
    respuesta = navegador.get("/portal/ventas/nueva")

    assert '<option value="3"' not in respuesta.text
    assert "Lima triangular" not in respuesta.text


def test_agregar_fila_conserva_lo_escrito_y_no_registra(navegador, ventas):
    respuesta = navegador.post(
        "/portal/ventas/nueva", data=venta(("1", "1,5"), ("", ""), accion="agregar_fila")
    )

    assert respuesta.status_code == 200
    assert respuesta.text.count('name="producto_id"') == 3
    assert 'value="1,5"' in respuesta.text
    assert ventas.listar_recientes(10) == []


def test_no_se_pueden_agregar_filas_sin_limite(navegador):
    filas = [("", "")] * rutas.FILAS_MAXIMAS

    respuesta = navegador.post("/portal/ventas/nueva", data=venta(*filas, accion="agregar_fila"))

    assert respuesta.text.count('name="producto_id"') == rutas.FILAS_MAXIMAS
    assert 'value="agregar_fila"' not in respuesta.text


# ---------- Registrar ----------


def test_registrar_venta_redirige_al_recibo_y_descuenta(navegador, productos):
    respuesta = navegador.post(
        "/portal/ventas/nueva", data=venta(("2", "2,5"), ("1", "1"), ("", ""))
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/portal/ventas/1?registrada=1"
    assert productos.buscar_por_id(2).cantidad == Decimal("97.5")
    assert productos.buscar_por_id(1).cantidad == Decimal("1")


def test_recibo_muestra_detalle_total_y_hora_de_honduras(navegador):
    navegador.post("/portal/ventas/nueva", data=venta(("2", "2,5"), ("1", "1")))

    respuesta = navegador.get("/portal/ventas/1", params={"registrada": "1"})

    assert respuesta.status_code == 200
    assert "Venta registrada" in respuesta.text
    assert "Concentrado de cerdo" in respuesta.text
    assert "L 31.25" in respuesta.text  # 2.5 x 12.50
    assert "L 981.25" in respuesta.text  # total
    assert "02/12/2026 12:00 p. m." in respuesta.text
    assert respuesta.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "filas, mensaje",
    [
        ([("", ""), ("", "")], "Agrega al menos un producto"),
        ([("1", "")], "Fila 1: escribe la cantidad"),
        ([("", ""), ("", "2")], "Fila 2: elige el producto"),
        ([("1", "0")], "Fila 1: La cantidad vendida debe ser mayor que 0"),
        ([("1", "abc")], "Fila 1: La cantidad vendida debe ser un número"),
        ([("x", "1")], "Fila 1: elige un producto de la lista"),
        ([("1", "1"), ("1", "1")], "Hay productos repetidos"),
        ([("1", "5")], "No hay suficiente"),
        ([("99", "1")], "ya no existe"),
    ],
)
def test_errores_muestran_mensaje_y_no_venden_nada(navegador, productos, ventas, filas, mensaje):
    respuesta = navegador.post("/portal/ventas/nueva", data=venta(*filas))

    assert respuesta.status_code == 422
    assert mensaje in respuesta.text.replace("&#34;", '"')
    assert ventas.listar_recientes(10) == []
    assert productos.buscar_por_id(1).cantidad == Decimal("2")


def test_tras_un_error_se_conserva_lo_escrito(navegador):
    respuesta = navegador.post("/portal/ventas/nueva", data=venta(("1", "5"), ("2", "3")))

    assert 'value="5"' in respuesta.text
    assert 'value="3"' in respuesta.text
    assert respuesta.text.count("selected") == 2


# ---------- Detalle y lista ----------


def test_venta_inexistente_da_404(navegador):
    assert navegador.get("/portal/ventas/99").status_code == 404


def test_lista_vacia(navegador):
    respuesta = navegador.get("/portal/ventas")

    assert "Todavía no hay ventas registradas" in respuesta.text


def test_lista_muestra_ventas_recientes(navegador):
    navegador.post("/portal/ventas/nueva", data=venta(("2", "2")))

    respuesta = navegador.get("/portal/ventas")

    assert "1 venta reciente" in respuesta.text
    assert "L 25.00" in respuesta.text
    assert 'href="/portal/ventas/1"' in respuesta.text


def test_portal_enlaza_a_ventas(navegador):
    respuesta = navegador.get("/portal")

    assert 'href="/portal/ventas/nueva"' in respuesta.text
    assert 'href="/portal/ventas"' in respuesta.text
    assert "Próximamente" not in respuesta.text


# ---------- Formato de fecha ----------


@pytest.mark.parametrize(
    "utc, texto",
    [
        (datetime(2026, 12, 2, 23, 15, tzinfo=UTC), "02/12/2026 5:15 p. m."),
        (datetime(2026, 12, 3, 5, 59, tzinfo=UTC), "02/12/2026 11:59 p. m."),  # aún es día 2
        (datetime(2026, 12, 2, 6, 5, tzinfo=UTC), "02/12/2026 12:05 a. m."),
        (datetime(2026, 12, 2, 15, 0, tzinfo=UTC), "02/12/2026 9:00 a. m."),
    ],
)
def test_fecha_en_hora_de_honduras(utc, texto):
    assert formato_fecha_hora(utc) == texto


# ---------- Eliminar ----------


def registrar_una(navegador):
    navegador.post("/portal/ventas/nueva", data=venta(("2", "2,5"), ("1", "1")))


@pytest.mark.parametrize("metodo", ["get", "post"])
def test_eliminar_exige_sesion(navegador, productos, metodo):
    registrar_una(navegador)
    navegador.cookies.clear()

    respuesta = getattr(navegador, metodo)("/portal/ventas/1/eliminar")

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/login"
    assert productos.buscar_por_id(1).cantidad == Decimal("1")  # no se devolvió nada


def test_lista_y_recibo_tienen_boton_eliminar(navegador):
    registrar_una(navegador)

    assert 'href="/portal/ventas/1/eliminar"' in navegador.get("/portal/ventas").text
    assert 'href="/portal/ventas/1/eliminar"' in navegador.get("/portal/ventas/1").text


def test_confirmacion_muestra_lo_que_vuelve_al_inventario_sin_borrar(navegador, ventas):
    registrar_una(navegador)

    respuesta = navegador.get("/portal/ventas/1/eliminar")

    assert respuesta.status_code == 200
    assert "¿Eliminar la venta 1?" in respuesta.text
    assert "+ 2.5" in respuesta.text
    assert "Concentrado de cerdo" in respuesta.text
    assert 'method="post" action="/portal/ventas/1/eliminar"' in respuesta.text
    assert ventas.buscar_por_id(1) is not None  # mirar la confirmación no borra


def test_eliminar_devuelve_existencia_y_avisa(navegador, productos, ventas):
    registrar_una(navegador)

    respuesta = navegador.post("/portal/ventas/1/eliminar")

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/portal/ventas?eliminada=1"
    assert productos.buscar_por_id(1).cantidad == Decimal("2")
    assert productos.buscar_por_id(2).cantidad == Decimal("100")
    assert ventas.buscar_por_id(1) is None
    lista = navegador.get(respuesta.headers["location"])
    assert "Se eliminó la venta 1" in lista.text


@pytest.mark.parametrize("metodo", ["get", "post"])
def test_eliminar_venta_inexistente_da_404(navegador, metodo):
    assert getattr(navegador, metodo)("/portal/ventas/99/eliminar").status_code == 404
