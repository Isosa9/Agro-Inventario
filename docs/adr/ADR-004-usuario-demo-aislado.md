# ADR-004: Usuario demo con datos aislados en un esquema "demo"

- **Estado:** Aceptada
- **Fecha:** 2026-12-10
- **Etapa:** después de la Etapa 9, para el acceso de evaluación

## Contexto

La plataforma del curso pide un usuario DEMO para que el profesor use la aplicación en vivo,
en el mismo dominio, sin las credenciales reales del cliente.

La aplicación tiene **un solo inventario**: el backend consulta Supabase con la clave `service_role`,
y cualquier usuario que inicia sesión ve y modifica los mismos datos. Un usuario demo "normal"
habría podido:

- ver las ventas y los montos reales de la tienda;
- registrar o eliminar ventas que descuentan o devuelven existencias reales y alteran los reportes.

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Usuario demo sobre los datos reales | Nada que construir | Expone y modifica el negocio real: descartada |
| B. Usuario demo de solo lectura | Simple | El profesor no puede registrar ventas, que es la funcionalidad principal |
| C. Otro proyecto de Supabase y otro despliegue | Aislamiento total | Otro dominio: la plataforma exige el mismo; doble mantenimiento |
| **D. Esquema `demo` en la misma base** | Mismo sitio, mismas reglas, datos separados | Una migración más y exponer el esquema en la API |

## Decisión

**Opción D.** La migración `006_esquema_demo.sql` crea el esquema `demo` con la misma estructura
que `public` (`LIKE ... INCLUDING ALL` y llaves foráneas propias), las mismas políticas RLS
restrictivas y una copia de `registrar_venta` y `eliminar_venta`. La copia se genera a partir de las
funciones reales con `pg_get_functiondef`, así que la lógica de ventas tiene una sola versión (DRY).
`demo.reiniciar_datos()` deja los datos de ejemplo como nuevos y solo se ejecuta desde el SQL Editor.

En Python solo cambia **qué cliente se enchufa** (arquitectura de cebolla, ADR-003):

- `UsuarioSesion.demo` se lee de `app_metadata.demo`, que solo puede escribir el servidor o la dueña
  desde el panel de Supabase. **No** se usa `user_metadata`, porque el propio usuario puede
  modificarlo con su token.
- `dependencias.cliente_para(usuario)` es el único punto que decide: demo → `obtener_cliente_demo()`
  (cliente aparte, con `ClientOptions(schema="demo")`); si no, `obtener_cliente()`.
- Dominio, casos de uso, adaptadores y plantillas no cambian. El portal muestra un aviso "Modo demo".

## Consecuencias

- ✅ El profesor usa todas las funciones con datos de ejemplo; el inventario real no se toca.
- ✅ Nadie puede pasar del demo a los datos reales cambiando sus propios metadatos.
- ✅ Pruebas: el usuario demo siempre recibe el cliente del esquema demo; en integración, el demo
  solo tiene productos marcados "(demo)" y los datos reales ninguno.
- ⚠️ En Supabase hay que agregar `demo` en *Project Settings → Data API → Exposed schemas*.
  Aun expuesto, `anon` y `authenticated` no tienen permiso sobre el esquema y RLS lo deniega.
- ⚠️ Si cambian las tablas o funciones de `public`, hay que volver a ejecutar la migración 006
  (eso reinicia los datos demo).
