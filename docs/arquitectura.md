# Arquitectura - Sistema de Inventario Agrocomercial

Documento vivo: se actualiza en cada etapa. Las decisiones importantes se registran como ADRs
(*Architecture Decision Records*) en [`docs/adr/`](adr/).

| ADR | Decisión |
|---|---|
| [ADR-001](adr/ADR-001-persistencia.md) | Usar PostgreSQL gestionado en Supabase con la venta como transacción atómica en la base de datos |
| [ADR-002](adr/ADR-002-autenticacion.md) | Usar Supabase Auth con sesión en cookie HttpOnly validada en el servidor |
| [ADR-003](adr/ADR-003-arquitectura-cebolla.md) | Organizar el código en anillos (dominio, casos de uso, adaptadores) con puertos |
| [ADR-004](adr/ADR-004-usuario-demo-aislado.md) | Usuario demo con datos aislados en un esquema "demo" |

## 1. Requisitos funcionales

| ID | Requisito |
|---|---|
| RF-01 | Registrar producto (nombre, precio, cantidad) |
| RF-02 | Listar productos con su cantidad disponible |
| RF-03 | Actualizar nombre, precio o cantidad de un producto |
| RF-04 | Listar productos agotados (cantidad = 0) |
| RF-05 | Registrar venta con uno o varios productos |
| RF-06 | Descontar automáticamente el inventario vendido |
| RF-07 | Rechazar la venta completa si no hay existencias suficientes |
| RF-08 | Guardar fecha, productos, cantidades, precio unitario y total |
| RF-09 | Consultar ventas de un día |
| RF-10 | Total de ingresos por día |
| RF-11 | Productos vendidos y cantidades en un período |

**Reglas:** nombre obligatorio y único; precio > 0; cantidad >= 0 (decimales permitidos);
venta con al menos un producto y cantidades > 0; secretos solo en `.env`.

**Requisitos no funcionales:** sitio en HTTPS (Vercel), PWA instalable, diseño responsive,
SEO y Open Graph, headers de seguridad, página 404, healthcheck JSON, login real y portal privado
que no muestre datos sin sesión.

**Fuera de alcance (YAGNI):** roles y permisos, registro público de usuarios, proveedores, compras, facturación.

## 2. Diagramas C4

El modelo C4 describe el sistema en niveles de zoom: contexto (quién lo usa y con qué se conecta),
contenedores (qué piezas se despliegan) y componentes (cómo está organizado el código por dentro).

### Nivel 1 - Contexto

```mermaid
C4Context
    title Contexto del sistema AgroInventario

    Person(duena, "Dueña de la agrocomercial", "Registra productos y ventas; consulta existencias e ingresos")
    Person(dev, "Desarrolladora", "Mantiene el código y publica cambios")
    System(agro, "AgroInventario", "Aplicación web para el inventario y las ventas")
    System_Ext(github, "GitHub", "Repositorio de código e integración continua")
    System_Ext(supabase, "Supabase", "Base de datos PostgreSQL y autenticación")
    System_Ext(vercel, "Vercel", "Publica la aplicación en HTTPS")

    Rel(duena, agro, "Usa desde el celular o la PC", "HTTPS")
    Rel(dev, github, "Sube cambios con Pull Requests")
    Rel(agro, supabase, "Lee y escribe datos; valida sesiones", "HTTPS")
    Rel(github, vercel, "Publica al hacer merge a main")
    Rel(vercel, agro, "Ejecuta y sirve")

    UpdateRelStyle(vercel, agro, $offsetX="70", $offsetY="-45")
    UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
```

### Nivel 2 - Contenedores

Qué piezas se despliegan y cómo se comunican (diagrama de contenedores C4 dibujado como flowchart para mayor legibilidad).

```mermaid
flowchart LR
    duena(["👤 Dueña de la agrocomercial<br/><i>Navegador o PWA en el celular</i>"])

    subgraph vercel["Vercel"]
        cdn["<b>Archivos estáticos</b><br/>CDN de Vercel<br/><i>CSS, JS, íconos, manifest,<br/>service worker</i>"]
        web["<b>Aplicación web</b><br/>Python · FastAPI · Jinja2<br/><i>Páginas HTML, login, portal,<br/>/api/health</i>"]
    end

    subgraph supa["Supabase"]
        db[("<b>Base de datos</b><br/>PostgreSQL<br/><i>5 tablas, registrar_venta, RLS</i>")]
        auth["<b>Supabase Auth</b><br/><i>Usuarios, contraseñas cifradas,<br/>tokens de sesión</i>"]
    end

    duena -->|"Descarga recursos<br/>HTTPS"| cdn
    duena -->|"Navega e inicia sesión<br/>HTTPS + cookie HttpOnly"| web
    web -->|"Consulta y modifica datos<br/>clave del servidor"| db
    web -->|"Inicia sesión y<br/>valida tokens"| auth
```

### Nivel 3 - Componentes: la regla de la cebolla

Las dependencias apuntan siempre hacia el centro (detalle en [ADR-003](adr/ADR-003-arquitectura-cebolla.md)).
`tests/unitarias/test_arquitectura.py` lo verifica en cada PR.

```mermaid
flowchart LR
    navegador([Navegador]) -->|HTTPS| web

    subgraph borde["🧱 Adaptadores (borde)"]
        web["web/<br/>FastAPI: portal, productos,<br/>ventas, reportes, login, health"]
        supa["adaptadores/<br/>Repositorios Supabase"]
        memoria["adaptadores/<br/>Repositorios en memoria"]
        db["db/cliente.py"]
    end

    subgraph medio["⚙️ Casos de uso"]
        resumen["casos_de_uso/<br/>resumen_inventario · productos<br/>· ventas · reportes"]
    end

    subgraph centro["🎯 Dominio"]
        puerto["puertos.py<br/>RepositorioProductos<br/>RepositorioCatalogos<br/>RepositorioVentas"]
        entidades["producto.py · venta.py<br/>catalogo.py · reglas.py<br/>reportes.py"]
    end

    web --> resumen
    resumen --> puerto
    resumen --> entidades
    supa -. implementa .-> puerto
    memoria -. implementa .-> puerto
    memoria --> entidades
    supa --> db
    db -->|PostgREST| pg[(PostgreSQL)]
    web -->|Auth API| auth[[Supabase Auth]]
```

Los repositorios en memoria (`RepositorioProductosEnMemoria`, `RepositorioVentasEnMemoria`) se usan en
las pruebas; en producción, `web/dependencias.py` enchufa los de Supabase. `RepositorioVentasSupabase`
llama a las funciones atómicas `registrar_venta` y `eliminar_venta` (RPC) y traduce sus códigos
AG001–AG006 a errores del negocio.

## 3. Modelo de datos (Supabase / PostgreSQL)

```mermaid
erDiagram
    unidad_medida ||--o{ producto : "mide"
    categoria ||--o{ producto : "agrupa"
    producto ||--o{ detalle_venta : "se vende en"
    venta ||--|{ detalle_venta : "contiene"

    unidad_medida {
        bigint id PK
        text nombre UK
        text abreviatura UK
    }
    categoria {
        bigint id PK
        text nombre UK
    }
    producto {
        bigint id PK
        text nombre UK
        numeric precio "mayor que 0"
        numeric cantidad "mayor o igual a 0, 3 decimales"
        bigint categoria_id FK
        bigint unidad_medida_id FK
        timestamptz creado_en
    }
    venta {
        bigint id PK
        timestamptz fecha
        numeric total
    }
    detalle_venta {
        bigint id PK
        bigint venta_id FK
        bigint producto_id FK
        numeric cantidad "mayor que 0"
        numeric precio_unitario "copiado al vender"
        numeric subtotal "calculado por la BD"
    }
```

Decisiones (detalle en [ADR-001](adr/ADR-001-persistencia.md)):
- `NUMERIC` en lugar de `float` para evitar errores de redondeo.
- `CHECK` en la base de datos como última barrera (precio > 0, cantidad >= 0).
- Totales diarios se calculan con consultas, no se almacenan (DRY).
- `registrar_venta(jsonb)`: función atómica con `FOR UPDATE`; todo o nada.
  Códigos: `AG001` venta vacía, `AG002` cantidad inválida, `AG003` producto no existe,
  `AG004` stock insuficiente, `AG005` producto repetido.
- Esquema `demo` (migración 006): copia aislada de las tablas, políticas y funciones de ventas para
  el usuario de demostración, que nunca toca `public`
  ([ADR-004](adr/ADR-004-usuario-demo-aislado.md)).
- `eliminar_venta(bigint)` (migración 005): lo contrario de `registrar_venta`. Bloquea la venta y sus
  productos (en orden de id, para no cruzarse con una venta simultánea), devuelve al inventario lo
  vendido y borra la venta; los detalles caen por `on delete cascade`. Todo o nada.
  `AG006` venta no existe (por ejemplo, ya eliminada): no se devuelve la existencia dos veces.
- RLS activo en las 5 tablas, con políticas `RESTRICTIVE` `denegar_clientes_<tabla>` para los roles
  `anon` y `authenticated`: los clientes nunca acceden directo a las tablas; solo el backend, con la clave
  `service_role`, lee y escribe (migración 004).
- `exportar_esquema()` lee el catálogo de PostgreSQL y genera el esquema real en JSON;
  `python -m inventario.herramientas.exportar_esquema` lo guarda en [`docs/db-export.json`](db-export.json).

Scripts en `supabase/migraciones/`, ejecutados en orden. Son la única fuente de verdad del esquema
(antes existía un script combinado que duplicaba las migraciones; se eliminó por DRY).

### Reportes y zona horaria

Las fechas se guardan en UTC. `dominio/reportes.py` define el día de la tienda en hora de Honduras
(UTC-6, sin horario de verano) y lo convierte a un rango UTC `[inicio, fin)`. Por ejemplo, el
2 de diciembre va de `2026-12-02T06:00Z` a `2026-12-03T06:00Z`, así que una venta de las 7:45 p. m.
cuenta para su día y no para el siguiente. Las sumas se hacen en Python con `Decimal` (sin SQL nuevo).
`RepositorioVentasSupabase.listar_entre` lee de 1000 en 1000 filas, el máximo que PostgREST
entrega por consulta, para que un período grande no salga incompleto.

## 4. Capas de la aplicación

| Capa | Responsabilidad | Estado |
|---|---|---|
| `web/app.py` | Arma la aplicación: rutas, healthcheck, errores | ✅ |
| `web/sesion.py` | Login, logout y dependencia `correo_requerido` | ✅ |
| `web/autenticacion.py` | Habla con Supabase Auth (iniciar sesión, validar token) | ✅ |
| `web/portal.py` | Resumen del inventario | ✅ |
| `web/productos.py` | Lista, búsqueda, agotados, registrar y editar productos | ✅ |
| `web/ventas.py` | Registrar venta de varios productos, recibo, ventas recientes y eliminar venta (con confirmación) | ✅ |
| `web/reportes.py` | Ventas de un día y resumen de un período | ✅ |
| `web/dependencias.py` | Elige los adaptadores reales; toda página privada exige sesión | ✅ |
| `web/plantillas.py` | Configuración única de Jinja2 | ✅ |
| `adaptadores/` | Implementan los puertos: Supabase (producción) y memoria (pruebas) | ✅ |
| `dominio/` | Entidades (`Producto`, `Venta`…), reglas y puertos; sin frameworks | ✅ |
| `casos_de_uso/` | Lo que el usuario puede hacer; reciben el repositorio por parámetro | ✅ |
| `db/cliente.py` | Crear la conexión una sola vez | ✅ |
| `config.py` | Leer `.env` | ✅ |
| `errores.py` | Excepciones propias | ✅ |

**Despliegue:** `app.py` (raíz) expone la app de FastAPI para Vercel; `public/` lo sirve el CDN
de Vercel; `vercel.json` define los headers de seguridad. Cada merge a `main` se publica solo.

### Seguridad de la sesión (detalle en [ADR-002](adr/ADR-002-autenticacion.md))

- Supabase Auth guarda las contraseñas cifradas; no se implementa un sistema propio.
- Cookie `sesion`: `HttpOnly`, `Secure`, `SameSite=Lax`, dura lo mismo que el token (1 h).
- Cada visita a `/portal` valida el token con Supabase. Sin sesión no se consulta la base de datos.
- El portal responde con `Cache-Control: no-store` y `noindex`.

## 5. Pruebas

- `tests/unitarias/`: sin internet, con mocks. `pytest -m "not integracion"`
- `tests/integracion/`: contra Supabase real; se omiten si no hay `.env`. No modifican el inventario:
  de `registrar_venta` solo prueban ventas que la base rechaza (la transacción se deshace).
- GitHub Actions ejecuta en cada Pull Request: instalación bloqueada por hash, `ruff`, `pytest` con cobertura
  y análisis de SonarCloud. La rama `main` está protegida y exige que el CI pase.
- Cobertura versionada en `coverage/lcov.info`.

## 6. Git

GitHub Flow: `main` estable + ramas `feature/*`, `fix/*`, `chore/*`, `docs/*` integradas por Pull Request.
Commits con Conventional Commits (`feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`, `ci:`).

## 7. Bitácora de avances

| Etapa | Estado | Resultado |
|---|---|---|
| 1. Requisitos y arquitectura | ✅ | Este documento |
| 2. Base de datos | ✅ | 5 tablas, función de venta atómica, 58 productos, 7 verificaciones SQL |
| 3. Entorno Python + Git | ✅ | Config, conexión, CI con GitHub Actions, 12 pruebas |
| 4. Sitio web en Vercel | ✅ | FastAPI, PWA, SEO, headers, 404, healthcheck |
| 5. Login y portal privado | ✅ | Supabase Auth, cookie HttpOnly/Secure, portal protegido; 20/20 en la plataforma |
| Documentación C4 + ADRs | ✅ | Diagramas de contexto, contenedores y componentes; ADR-001 y ADR-002 |
| Modelo de datos exportado | ✅ | Políticas RLS explícitas, `exportar_esquema()`, `docs/db-export.json` |
| Calidad de código | ✅ | Dependencias bloqueadas con hash, ruff, cobertura, SonarCloud, página 500, DRY del cliente |
| 6. Modelos y validadores | ✅ | `Producto`, `ItemVenta`, `DetalleVenta`, `Venta`; reglas con `Decimal`; 100 % de cobertura |
| Usuario demo aislado | ✅ | Esquema `demo` (migración 006), `app_metadata.demo`, `cliente_para(usuario)`; ADR-004 |
| Arquitectura de cebolla | ✅ | `dominio/`, `casos_de_uso/`, `adaptadores/`, puerto `RepositorioProductos`, repositorio en memoria, prueba de arquitectura; ADR-003 |
| 7. Productos | ✅ | RF-01 a RF-04 en el portal; búsqueda sin mayúsculas ni tildes; nombre único; 98 % de cobertura |
| 8. Ventas | ✅ | RF-05 a RF-08: venta de varios productos con la función atómica, recibo, ventas recientes; puerto `RepositorioVentas`; integración sin modificar el inventario |
| 9. Reportes | ✅ | RF-09 a RF-11: ventas del día, ingresos por día y productos vendidos por período; días en hora de Honduras; lectura paginada; lo vendido hoy en el portal |
