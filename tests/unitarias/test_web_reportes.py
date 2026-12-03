"""Páginas de reportes del portal, con adaptadores en memoria y la fecha fija."""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from inventario.adaptadores.repositorio_productos_memoria import RepositorioProductosEnMemoria
from inventario.adaptadores.repositorio_ventas_memoria import RepositorioVentasEnMemoria
from inventario.dominio.producto import Producto
from inventario.dominio.venta import ItemVenta
from inventario.web import autenticacion
from inventario.web.app import app
from inventario.web.dependencias import fecha_de_hoy, repositorio_productos, repositorio_ventas
from inventario.web.plantillas import formato_fecha
from inventario.web.sesion import COOKIE_SESION

TOKEN = "token-valido"
HOY = date(2026, 12, 2)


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
    momentos = iter(
        [
            datetime(2026, 12, 1, 15, tzinfo=UTC),  # martes 1, 9:00 a. m.
            datetime(2026, 12, 2, 14, 30, tzinfo=UTC),  # miércoles 2, 8:30 a. m.
            datetime(2026, 12, 3, 1, 45, tzinfo=UTC),  # miércoles 2, 7:45 p. m. (UTC ya es día 3)
        ]
    )
    repositorio = RepositorioVentasEnMemoria(productos, reloj=lambda: next(momentos))
    repositorio.registrar([ItemVenta(1, "10")])  # L 125.00
    repositorio.registrar([ItemVenta(2, "1")])  # L 950.00
    repositorio.registrar([ItemVenta(1, "2.5"), ItemVenta(2, "1")])  # L 981.25
    return repositorio


@pytest.fixture
def navegador(productos, ventas, monkeypatch):
    app.dependency_overrides[repositorio_productos] = lambda: productos
    app.dependency_overrides[repositorio_ventas] = lambda: ventas
    app.dependency_overrides[fecha_de_hoy] = lambda: HOY
    monkeypatch.setattr(
        autenticacion,
        "usuario_del_token",
        lambda t: autenticacion.UsuarioSesion("duena@agro.com", "Duena") if t == TOKEN else None,
    )
    cliente = TestClient(app, base_url="https://testserver", follow_redirects=False)
    cliente.cookies.set(COOKIE_SESION, TOKEN)
    yield cliente
    app.dependency_overrides.clear()


@pytest.mark.parametrize("ruta", ["/portal/reportes", "/portal/reportes/periodo"])
def test_reportes_exigen_sesion(navegador, ruta):
    navegador.cookies.clear()

    respuesta = navegador.get(ruta)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/login"


# ---------- Reporte del día (RF-09, RF-10) ----------


def test_reporte_de_hoy_por_defecto_incluye_ventas_de_la_noche(navegador):
    respuesta = navegador.get("/portal/reportes")

    assert respuesta.status_code == 200
    assert respuesta.headers["cache-control"] == "no-store"
    assert "Hoy, miércoles 02/12/2026" in respuesta.text
    assert "L 1,931.25" in respuesta.text  # 950 + 981.25
    assert "7:45 p. m." in respuesta.text  # la venta de la noche cuenta para hoy
    assert "Venta 1<" not in respuesta.text  # la del martes no
    assert "Día siguiente" not in respuesta.text  # no se navega al futuro


def test_reporte_de_otro_dia_con_navegacion(navegador):
    respuesta = navegador.get("/portal/reportes", params={"dia": "2026-12-01"})

    assert "martes 01/12/2026" in respuesta.text
    assert "L 125.00" in respuesta.text
    assert 'href="/portal/reportes?dia=2026-11-30"' in respuesta.text
    assert 'href="/portal/reportes?dia=2026-12-02"' in respuesta.text


def test_dia_sin_ventas(navegador):
    respuesta = navegador.get("/portal/reportes", params={"dia": "2026-11-15"})

    assert "No hubo ventas este día" in respuesta.text
    assert "L 0.00" in respuesta.text


def test_fecha_invalida_muestra_mensaje(navegador):
    respuesta = navegador.get("/portal/reportes", params={"dia": "2026-13-45"})

    assert respuesta.status_code == 422
    assert "La fecha no es válida" in respuesta.text


# ---------- Reporte por período (RF-10, RF-11) ----------


def test_periodo_por_defecto_es_este_mes(navegador):
    respuesta = navegador.get("/portal/reportes/periodo")

    assert respuesta.status_code == 200
    assert "Del martes 01/12/2026 al miércoles 02/12/2026" in respuesta.text
    assert "L 2,056.25" in respuesta.text  # total del período


def test_periodo_muestra_ingresos_por_dia_y_productos_vendidos(navegador):
    respuesta = navegador.get(
        "/portal/reportes/periodo", params={"desde": "2026-12-01", "hasta": "2026-12-02"}
    )
    texto = respuesta.text

    assert 'href="/portal/reportes?dia=2026-12-01"' in texto
    assert "L 1,931.25" in texto  # ingresos del miércoles
    # Catosal dejó más dinero, así que aparece antes que el concentrado
    assert texto.index("Catosal 100 ml") < texto.index("Concentrado de cerdo")
    assert ">12.5<" in texto  # 10 + 2.5 de concentrado
    assert "L 1,900.00" in texto  # 2 x 950 de Catosal


def test_periodo_sin_ventas(navegador):
    respuesta = navegador.get(
        "/portal/reportes/periodo", params={"desde": "2026-11-01", "hasta": "2026-11-30"}
    )

    assert "No hubo ventas en este período" in respuesta.text


@pytest.mark.parametrize(
    "desde, hasta, mensaje",
    [
        ("2026-12-05", "2026-12-01", "no puede ser posterior"),
        ("2024-01-01", "2026-12-01", "366 días"),
        ("ayer", "2026-12-01", "La fecha inicial no es válida"),
        ("2026-12-01", "x", "La fecha final no es válida"),
    ],
)
def test_periodo_invalido_muestra_mensaje_y_conserva_fechas(navegador, desde, hasta, mensaje):
    respuesta = navegador.get("/portal/reportes/periodo", params={"desde": desde, "hasta": hasta})

    assert respuesta.status_code == 422
    assert mensaje in respuesta.text
    assert f'value="{desde}"' in respuesta.text


def test_atajos_de_periodo(navegador):
    respuesta = navegador.get("/portal/reportes/periodo")

    assert "desde=2026-11-26&amp;hasta=2026-12-02" in respuesta.text  # últimos 7 días
    assert "desde=2026-11-01&amp;hasta=2026-11-30" in respuesta.text  # mes anterior


# ---------- Portal ----------


def test_portal_muestra_lo_vendido_hoy(navegador):
    respuesta = navegador.get("/portal")

    assert "Vendido hoy" in respuesta.text
    assert "L 1,931.25" in respuesta.text
    assert "2 ventas" in respuesta.text
    assert 'href="/portal/reportes"' in respuesta.text


def test_formato_de_fecha_con_dia_de_la_semana():
    assert formato_fecha(date(2026, 12, 6)) == "domingo 06/12/2026"
