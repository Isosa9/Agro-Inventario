"""Verifica los archivos estáticos que Vercel publica desde public/."""

import base64
import hashlib
import json
import re
from pathlib import Path

import pytest

from inventario import CODIGO_VERIFICACION

RAIZ = Path(__file__).resolve().parents[2]
PUBLIC = RAIZ / "public"


@pytest.fixture(scope="module")
def manifest():
    return json.loads((PUBLIC / "manifest.webmanifest").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "archivo",
    [
        "favicon.ico",
        "img/logo-agro-mg.webp",
        "sw.js",
        "robots.txt",
        "offline.html",
        "og-image.png",
        "iconos/apple-touch-icon.png",
        "css/estilos.css",
        "js/app.js",
    ],
)
def test_archivo_publico_existe(archivo):
    assert (PUBLIC / archivo).is_file()


CAMPOS_MANIFEST = (
    "name",
    "short_name",
    "start_url",
    "display",
    "theme_color",
    "background_color",
    "icons",
)


def test_manifest_tiene_campos_requeridos(manifest):
    for campo in CAMPOS_MANIFEST:
        assert manifest[campo]


def test_manifest_incluye_iconos_192_y_512_que_existen(manifest):
    tamanos = {icono["sizes"] for icono in manifest["icons"]}
    assert {"192x192", "512x512"} <= tamanos
    for icono in manifest["icons"]:
        assert (PUBLIC / icono["src"].lstrip("/")).is_file()


def test_css_es_responsive():
    assert "@media" in (PUBLIC / "css/estilos.css").read_text(encoding="utf-8")


def test_verificacion_txt_contiene_el_codigo():
    assert CODIGO_VERIFICACION in (PUBLIC / "verificacion.txt").read_text(encoding="utf-8")


def test_vercel_json_define_headers_de_seguridad():
    config = json.loads((RAIZ / "vercel.json").read_text(encoding="utf-8"))
    headers = {
        h["key"]
        for regla in config["headers"]
        if regla["source"] == "/(.*)"
        for h in regla["headers"]
    }
    assert {
        "Strict-Transport-Security",
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Content-Security-Policy",
    } <= headers


def test_service_worker_actualiza_los_archivos_estaticos():
    # stale-while-revalidate guarda la versión nueva (con cache-first los estilos se congelaban)
    sw = (PUBLIC / "sw.js").read_text(encoding="utf-8")

    assert "cache.put(request" in sw
    assert 'const VERSION = "agroinventario-v2"' in sw


def test_logo_es_liviano_para_celulares():
    assert (PUBLIC / "img/logo-agro-mg.webp").stat().st_size < 150_000


def test_manifest_usa_el_nombre_del_negocio(manifest):
    assert manifest["name"] == "AGRO M&G"
    assert len(manifest["short_name"]) <= 12  # se ve completo bajo el ícono del celular


# ---------- Presentación del producto (un solo HTML autocontenido) ----------

PRESENTACION = RAIZ / "public" / "presentacion.html"


def test_presentacion_es_autocontenida():
    html = PRESENTACION.read_text(encoding="utf-8")

    assert '<meta name="viewport"' in html
    assert "<script" not in html
    assert '<link rel="stylesheet"' not in html
    # Todas las imágenes van dentro del archivo (data: URI), ninguna se descarga aparte
    fuentes = re.findall(r'<img[^>]+src="([^"]+)"', html)
    assert len(fuentes) >= 3
    assert all(fuente.startswith("data:image/") for fuente in fuentes)


def test_presentacion_tiene_las_8_secciones_enlaces_y_codigo():
    html = PRESENTACION.read_text(encoding="utf-8")

    for seccion in [
        "problema", "solucion", "funcionalidades", "arquitectura",
        "tecnologias", "manual", "cliente", "autor",
    ]:  # fmt: skip
        assert f'<section id="{seccion}">' in html
    assert "https://agro-inventario-one.vercel.app" in html
    assert "https://github.com/Isosa9/Agro-Inventario" in html
    assert CODIGO_VERIFICACION in html


def test_csp_autoriza_solo_el_estilo_exacto_de_la_presentacion():
    # Sin 'unsafe-inline': la CSP permite ese bloque <style> por su hash SHA-256.
    # Si se edita el estilo de la presentación, hay que actualizar el hash en vercel.json.
    html = PRESENTACION.read_text(encoding="utf-8")
    estilo = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    huella = base64.b64encode(hashlib.sha256(estilo.encode()).digest()).decode()
    csp = (RAIZ / "vercel.json").read_text(encoding="utf-8")

    assert f"'sha256-{huella}'" in csp
    assert "unsafe-inline" not in csp
