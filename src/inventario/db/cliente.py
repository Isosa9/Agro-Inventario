"""Única responsabilidad: crear conexiones a Supabase."""

from functools import lru_cache

from supabase import Client, ClientOptions, create_client

from inventario.config import cargar_configuracion

ESQUEMA_DEMO = "demo"


def crear_cliente(esquema: str = "public") -> Client:
    """Crea un cliente nuevo de Supabase con la configuración del .env."""
    config = cargar_configuracion()
    return create_client(
        config.supabase_url, config.supabase_key, options=ClientOptions(schema=esquema)
    )


@lru_cache(maxsize=1)
def obtener_cliente() -> Client:
    """Cliente compartido para consultar datos. Se crea la primera vez y se reutiliza."""
    return crear_cliente()


@lru_cache(maxsize=1)
def obtener_cliente_demo() -> Client:
    """Cliente APARTE que consulta el esquema "demo" (migración 006).

    Es otro objeto, no una variante del compartido: así es imposible que una
    consulta del usuario demo termine en los datos reales de la tienda.
    """
    return crear_cliente(ESQUEMA_DEMO)
