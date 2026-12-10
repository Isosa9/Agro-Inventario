"""Única responsabilidad: iniciar sesión y validar sesiones con Supabase Auth."""

import logging
import re
from dataclasses import dataclass

from supabase import AuthApiError, Client

from inventario.db.cliente import crear_cliente
from inventario.errores import AutenticacionError

logger = logging.getLogger(__name__)

MENSAJE_CREDENCIALES = "Correo o contraseña incorrectos"


@dataclass(frozen=True)
class UsuarioSesion:
    """Quién inició sesión: su correo, el nombre con el que se le saluda y si es demo."""

    correo: str
    nombre: str
    demo: bool = False


def nombre_desde_correo(correo: str) -> str:
    """Nombre aproximado a partir del correo: "maria.lopez@x.com" -> "Maria".

    Toma la parte antes de @, se queda con la primera palabra y quita los números.
    """
    usuario = correo.split("@", 1)[0]
    primera_palabra = re.split(r"[._+\-]", usuario, maxsplit=1)[0]
    return re.sub(r"\d+", "", primera_palabra).capitalize()


@dataclass(frozen=True)
class Sesion:
    token: str
    correo: str
    expira_en_segundos: int


def _nuevo_cliente() -> Client:
    """Cliente aparte para Auth.

    Iniciar sesión cambia el estado interno del cliente de Supabase. Si usáramos
    el cliente compartido, sus consultas dejarían de usar la clave del servidor.
    """
    return crear_cliente()


def iniciar_sesion(correo: str, contrasena: str) -> Sesion:
    correo = correo.strip().lower()
    if not correo or not contrasena:
        raise AutenticacionError("Escribe tu correo y tu contraseña")

    try:
        respuesta = _nuevo_cliente().auth.sign_in_with_password(
            {"email": correo, "password": contrasena}
        )
    except AuthApiError as error:
        raise AutenticacionError(MENSAJE_CREDENCIALES) from error
    except Exception as error:
        logger.exception("Supabase Auth no respondió")
        raise AutenticacionError("No se pudo iniciar sesión. Intenta de nuevo.") from error

    if respuesta.session is None or respuesta.user is None:
        raise AutenticacionError(MENSAJE_CREDENCIALES)

    return Sesion(
        token=respuesta.session.access_token,
        correo=respuesta.user.email or correo,
        expira_en_segundos=respuesta.session.expires_in or 3600,
    )


def usuario_del_token(token: str | None) -> UsuarioSesion | None:
    """Devuelve quién inició sesión si el token es válido; si no, None.

    El nombre sale del campo "nombre" de los metadatos del usuario en Supabase Auth;
    si no existe, se deduce del correo.
    """
    if not token:
        return None
    try:
        respuesta = _nuevo_cliente().auth.get_user(token)
    except AuthApiError:
        return None  # token vencido o alterado: es normal, no se registra
    except Exception:
        # servicio caído o error inesperado: se trata como sin sesión, pero queda en el log
        logger.exception("No se pudo validar el token con Supabase Auth")
        return None
    if respuesta is None or respuesta.user is None or not respuesta.user.email:
        return None
    correo = respuesta.user.email
    metadatos = respuesta.user.user_metadata or {}
    nombre = str(metadatos.get("nombre") or "").strip() or nombre_desde_correo(correo)
    return UsuarioSesion(correo=correo, nombre=nombre, demo=es_usuario_demo(respuesta.user))


def es_usuario_demo(usuario) -> bool:
    """True solo si app_metadata.demo es exactamente true.

    Se lee de app_metadata y NO de user_metadata: user_metadata lo puede cambiar
    el propio usuario con su token; app_metadata solo el servidor (service_role)
    o la dueña desde el panel de Supabase. Así nadie puede salir del modo demo
    hacia los datos reales.
    """
    return (getattr(usuario, "app_metadata", None) or {}).get("demo") is True
