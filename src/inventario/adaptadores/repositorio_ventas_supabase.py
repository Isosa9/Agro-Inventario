"""Adaptador de producción: implementa RepositorioVentas con Supabase.

registrar() llama a la función registrar_venta de PostgreSQL (migración 002), que
valida, descuenta la existencia y guarda la venta en UNA transacción. Este archivo
solo traduce datos y errores: las reglas viven en el dominio y en la base de datos.
"""

from datetime import UTC, datetime

from postgrest.exceptions import APIError
from supabase import Client

from inventario.dominio.venta import DetalleVenta, ItemVenta, Venta
from inventario.errores import (
    ExistenciaInsuficienteError,
    InventarioError,
    ProductoNoEncontradoError,
    ValidacionError,
    VentaNoEncontradaError,
)

# PostgREST trae los detalles en la misma consulta gracias a la llave foránea
COLUMNAS = "id, fecha, detalle_venta(producto_id, cantidad, precio_unitario)"

# PostgREST entrega como máximo 1000 filas por consulta (límite por defecto de Supabase)
TAMANO_PAGINA = 1000

# Códigos propios que lanza registrar_venta (ver migración 002)
VENTA_INVALIDA = {"AG001", "AG002", "AG005"}
PRODUCTO_NO_EXISTE = "AG003"
STOCK_INSUFICIENTE = "AG004"
VENTA_NO_EXISTE = "AG006"  # migración 005


def items_a_parametro(items: list[ItemVenta]) -> list[dict]:
    # Decimal como texto: viaja en JSON sin perder precisión
    return [{"producto_id": item.producto_id, "cantidad": str(item.cantidad)} for item in items]


def texto_utc(momento: datetime) -> str:
    """ISO 8601 con "Z": sin el "+" de "+00:00", que en una URL puede leerse como espacio."""
    return momento.astimezone(UTC).isoformat().replace("+00:00", "Z")


def fila_a_venta(fila: dict) -> Venta:
    detalles = tuple(
        DetalleVenta(
            producto_id=detalle["producto_id"],
            cantidad=str(detalle["cantidad"]),
            precio_unitario=str(detalle["precio_unitario"]),
        )
        for detalle in sorted(fila["detalle_venta"], key=lambda d: d["producto_id"])
    )
    return Venta(detalles, id=fila["id"], fecha=datetime.fromisoformat(fila["fecha"]))


class RepositorioVentasSupabase:
    TABLA = "venta"

    def __init__(self, cliente: Client):
        self._cliente = cliente

    def registrar(self, items: list[ItemVenta]) -> Venta:
        try:
            respuesta = self._cliente.rpc(
                "registrar_venta", {"p_items": items_a_parametro(items)}
            ).execute()
        except APIError as error:
            raise _traducir_error(error) from error
        venta = self.buscar_por_id(int(respuesta.data))
        if venta is None:  # pragma: no cover - la función acaba de crearla
            raise InventarioError("La venta se registró pero no se pudo leer")
        return venta

    def eliminar(self, venta_id: int) -> None:
        """Llama a eliminar_venta (migración 005): devuelve la existencia y borra, todo o nada."""
        try:
            self._cliente.rpc("eliminar_venta", {"p_venta_id": venta_id}).execute()
        except APIError as error:
            raise _traducir_error(error) from error

    def buscar_por_id(self, venta_id: int) -> Venta | None:
        respuesta = self._cliente.table(self.TABLA).select(COLUMNAS).eq("id", venta_id).execute()
        return fila_a_venta(respuesta.data[0]) if respuesta.data else None

    def listar_recientes(self, limite: int) -> list[Venta]:
        respuesta = (
            self._cliente.table(self.TABLA)
            .select(COLUMNAS)
            .order("fecha", desc=True)
            .order("id", desc=True)
            .limit(limite)
            .execute()
        )
        return [fila_a_venta(fila) for fila in respuesta.data]

    def listar_entre(self, inicio: datetime, fin: datetime) -> list[Venta]:
        """Lee página por página: sin esto, un período con más de 1000 ventas saldría incompleto."""
        ventas: list[Venta] = []
        while True:
            respuesta = (
                self._cliente.table(self.TABLA)
                .select(COLUMNAS)
                .gte("fecha", texto_utc(inicio))
                .lt("fecha", texto_utc(fin))
                .order("fecha")
                .order("id")
                .range(len(ventas), len(ventas) + TAMANO_PAGINA - 1)
                .execute()
            )
            ventas.extend(fila_a_venta(fila) for fila in respuesta.data)
            if len(respuesta.data) < TAMANO_PAGINA:
                return ventas


def _traducir_error(error: APIError) -> Exception:
    """Convierte los errores de registrar_venta en errores del negocio."""
    if error.code in VENTA_INVALIDA:
        return ValidacionError(error.message)
    if error.code == PRODUCTO_NO_EXISTE:
        return ProductoNoEncontradoError("Uno de los productos elegidos ya no existe")
    if error.code == VENTA_NO_EXISTE:
        return VentaNoEncontradaError("La venta no existe o ya se había eliminado")
    if error.code == STOCK_INSUFICIENTE:
        # Python ya revisó la existencia: si llega aquí, otra venta se adelantó
        return ExistenciaInsuficienteError(
            "La existencia cambió mientras se registraba la venta. "
            "Revisa las cantidades e inténtalo de nuevo."
        )
    return error
