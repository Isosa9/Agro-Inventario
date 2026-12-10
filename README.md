# AgroInventario

![Pruebas](https://github.com/Isosa9/Agro-Inventario/actions/workflows/pruebas.yml/badge.svg)

Sistema de inventario y ventas para una agrocomercial: productos veterinarios,
agroquímicos y concentrados que se venden por unidad o por peso (libras, quintales, litros).

**Código de verificación:** `LEARN-CAP-FE054BF4`

## Funcionalidades

**Inventario**
- Registrar productos con nombre, precio y cantidad disponible (admite decimales: 2.5 lb).
- Consultar productos y su existencia, actualizar sus datos e identificar productos agotados.

**Ventas**
- Registrar ventas de uno o varios productos.
- Descontar el inventario automáticamente y rechazar ventas sin existencias suficientes.
- Guardar fecha, productos, cantidades, precio unitario y total de cada venta.
- Eliminar una venta ya registrada, con confirmación: lo vendido vuelve al inventario.

**Reportes**
- Ventas por día, ingresos diarios y productos vendidos con sus cantidades.

## Tecnologías

| Herramienta | Uso |
|---|---|
| Python 3.11+ | Lenguaje principal |
| FastAPI + Jinja2 | Aplicación web y API JSON |
| Supabase (PostgreSQL) | Base de datos |
| Vercel | Publicación del sitio (HTTPS) |
| pytest | Pruebas unitarias y de integración |
| GitHub Actions | Integración continua (ejecuta las pruebas en cada push) |
| Git + GitHub Flow | Control de versiones con ramas y Pull Requests |

## Arquitectura

Arquitectura de cebolla (puertos y adaptadores): las dependencias apuntan siempre hacia el centro.

```
web (FastAPI) ──▶ casos_de_uso ──▶ dominio ◀── adaptadores (Supabase, memoria)
```

- **Dominio** (`dominio/`): `Producto`, `ItemVenta`, `DetalleVenta` y `Venta`, inmutables y válidos por
  construcción; reglas del negocio en `reglas.py` (precio > 0 con 2 decimales, cantidad ≥ 0 con 3 decimales,
  `Decimal` en lugar de `float`, coma decimal aceptada); puertos `RepositorioProductos`, `RepositorioCatalogos` y `RepositorioVentas` en `puertos.py`.
  No importa frameworks ni Supabase.
- **Casos de uso** (`casos_de_uso/`): lo que el usuario puede hacer (resumen del inventario; listar, buscar,
  registrar y actualizar productos; registrar y consultar ventas; reportes por día y por período). Reciben el repositorio por parámetro.
- **Adaptadores** (`adaptadores/`): repositorios de productos, catálogos y ventas para Supabase (producción)
  y en memoria (pruebas sin internet).
- **Web** (`web/`): adaptador de entrada con páginas HTML, healthcheck `/api/health` y PWA.
  Login con Supabase Auth; la sesión viaja en una cookie `HttpOnly` y `Secure`, y `/portal` exige
  sesión válida en el servidor.
- `tests/unitarias/test_arquitectura.py` verifica en cada PR que el dominio y los casos de uso
  no importen nada de los anillos exteriores.

La venta se registra con una **función atómica de PostgreSQL** (`registrar_venta`): valida existencias,
descuenta el inventario y guarda la venta en una sola transacción. Si un producto no alcanza, no se guarda nada.

Detalle completo, con diagramas C4, en [docs/arquitectura.md](docs/arquitectura.md).

Decisiones de arquitectura (ADRs):
- [ADR-001: PostgreSQL gestionado en Supabase con venta atómica](docs/adr/ADR-001-persistencia.md)
- [ADR-002: Supabase Auth con sesión en cookie HttpOnly](docs/adr/ADR-002-autenticacion.md)
- [ADR-003: Arquitectura de cebolla con puertos y adaptadores](docs/adr/ADR-003-arquitectura-cebolla.md)
- [ADR-004: Usuario demo con datos aislados](docs/adr/ADR-004-usuario-demo-aislado.md)

## Modelo de datos

```
unidad_medida 1──N producto N──1 categoria
                      │1
                      N
venta 1──────N detalle_venta
```

## Instalación (Windows / PowerShell)

```powershell
git clone https://github.com/Isosa9/Agro-Inventario.git
cd Agro-Inventario
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy env.example .env      # completar SUPABASE_URL y SUPABASE_KEY (clave secreta)
```

Base de datos: en Supabase > SQL Editor ejecutar **en orden** los archivos de
`supabase/migraciones/` (`001`, `002`, ...) y luego `supabase/verificacion_etapa2.sql`.
En una base existente, ejecutar solo las migraciones nuevas. Las migraciones son la única
fuente de verdad del esquema.

Exportar el esquema real a `docs/db-export.json`:

```powershell
python -m inventario.herramientas.exportar_esquema
```

## Sitio publicado

- Inicio: https://agro-inventario-one.vercel.app
- Presentación del producto (landing + manual): https://agro-inventario-one.vercel.app/presentacion.html
- Login: https://agro-inventario-one.vercel.app/login
- Portal privado: https://agro-inventario-one.vercel.app/portal
- Productos: https://agro-inventario-one.vercel.app/portal/productos
- Ventas: https://agro-inventario-one.vercel.app/portal/ventas
- Reportes: https://agro-inventario-one.vercel.app/portal/reportes
- Healthcheck: https://agro-inventario-one.vercel.app/api/health

## Usuarios

No hay registro público: es un sistema interno. En Supabase, *Authentication → Sign In / Providers*,
la opción **"Allow new users to sign up" está desactivada**. Las cuentas se crean desde el panel
(*Authentication → Users → Add user → Create new user*, con "Auto Confirm User").
Cada persona usa su propia cuenta; nunca se comparten contraseñas.

### Usuario demo (datos aislados)

Para evaluaciones existe un usuario de demostración que **no ve ni modifica el inventario real**:
la aplicación le asigna el esquema `demo` de la base, con productos y ventas de ejemplo
(ver [ADR-004](docs/adr/ADR-004-usuario-demo-aislado.md)).

1. Ejecutar `supabase/migraciones/006_esquema_demo.sql` en el SQL Editor.
2. *Project Settings → Data API → Exposed schemas*: agregar `demo`.
3. Crear el usuario (*Add user → Create new user*, "Auto Confirm User") y marcarlo como demo:

   ```sql
   update auth.users
      set raw_app_meta_data = raw_app_meta_data || '{"demo": true}'
    where email = 'demo@example.com';
   ```

4. Para dejar los datos de ejemplo como nuevos: `select demo.reiniciar_datos();`

## Ejecutar el sitio en tu computadora

```powershell
uvicorn app:app --reload
```

Abre http://127.0.0.1:8000. El healthcheck está en http://127.0.0.1:8000/api/health.

## Dependencias bloqueadas

`pyproject.toml` declara los rangos permitidos. `requirements.txt` (producción, lo usa Vercel) y
`requirements-dev.txt` (desarrollo y CI) fijan la **versión exacta y el hash SHA-256** de cada paquete,
para que cada instalación sea reproducible y ningún paquete alterado se instale.

Después de cambiar dependencias en `pyproject.toml`, regenerar ambos archivos:

```powershell
pip install uv
uv pip compile pyproject.toml --universal --generate-hashes --python-version 3.11 --no-header -o requirements.txt
uv pip compile pyproject.toml --extra dev --universal --generate-hashes --python-version 3.11 --no-header -o requirements-dev.txt
```

## Pruebas

```powershell
pytest                       # todas
pytest -m "not integracion"  # solo unitarias (sin internet)
pytest -m integracion        # solo contra Supabase
```

Las pruebas de integración se omiten automáticamente si no existe el archivo `.env`.

Cobertura (genera `coverage/lcov.info`, el reporte que se versiona en el repositorio):

```powershell
pytest --cov --cov-report=term --cov-report=lcov:coverage/lcov.info
```

Revisión de estilo y errores comunes: `ruff check .`

## Calidad (CI)

En cada Pull Request y en cada push a `main`, GitHub Actions:
1. Instala solo paquetes precompilados y verificados por hash
   (`pip install --only-binary :all: --require-hashes -r requirements-dev.txt`).
2. Ejecuta `ruff check .`.
3. Ejecuta `pytest` con cobertura.
4. Envía el análisis y la cobertura a [SonarCloud](https://sonarcloud.io/project/overview?id=Isosa9_Agro-Inventario).

La rama `main` está protegida: no se puede hacer merge si el CI falla.

## Estructura

```
app.py                 punto de entrada para Vercel
src/inventario/        código: dominio/, casos_de_uso/, adaptadores/, web/, db/
public/                archivos estáticos: CSS, JS, PWA, íconos, robots.txt
tests/unitarias/       pruebas aisladas con mocks
tests/integracion/     pruebas contra Supabase real
supabase/              scripts SQL (esquema, función de venta, datos)
docs/                  arquitectura y bitácora
.github/workflows/     integración continua
vercel.json            configuración de Vercel y headers de seguridad
```

## Principios aplicados

SRP, DRY, KISS y YAGNI; validación en dos niveles (Python y restricciones de la base de datos);
secretos fuera del repositorio (`.env` en `.gitignore`).

## Avance

| Etapa | Estado |
|---|---|
| 1. Requisitos y arquitectura | ✅ |
| 2. Base de datos | ✅ |
| 3. Entorno, conexión y pruebas | ✅ |
| 4. Sitio web publicado en Vercel (PWA, SEO, healthcheck) | ✅ |
| 5. Login y portal privado | ✅ |
| 6. Modelos y validadores | ✅ |
| Arquitectura de cebolla (puertos y adaptadores) | ✅ |
| 7. Productos (lista, búsqueda, agotados, registrar y editar) | ✅ |
| 8. Ventas (registrar venta de varios productos, recibo, ventas recientes) | ✅ |
| 9. Reportes (ventas del día, ingresos por día, productos vendidos por período) | ✅ |
