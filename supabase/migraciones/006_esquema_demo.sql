-- =====================================================================
-- 006_esquema_demo.sql
-- Copia AISLADA de la base para el usuario de demostración.
--
-- El usuario demo (marcado con app_metadata.demo = true en Supabase Auth)
-- entra al mismo sitio, pero la aplicación consulta el esquema "demo" en vez
-- de "public": ve y modifica SOLO datos de ejemplo, nunca el inventario real.
--
-- Requisitos (ver README, sección "Usuario demo"):
--   1. Ejecutar este archivo en el SQL Editor (se puede ejecutar más de una vez).
--   2. Project Settings → Data API → Exposed schemas: agregar "demo".
--   3. Para dejar los datos de ejemplo como nuevos:  select demo.reiniciar_datos();
-- =====================================================================

create schema if not exists demo;

-- ---------------------------------------------------------------------
-- 1. Tablas: misma estructura que public (columnas, identidad, CHECK,
--    valores por defecto e índices). LIKE no copia las llaves foráneas,
--    por eso se agregan abajo apuntando a las tablas del esquema demo.
-- ---------------------------------------------------------------------
create table if not exists demo.unidad_medida (like public.unidad_medida including all);
create table if not exists demo.categoria     (like public.categoria     including all);
create table if not exists demo.producto      (like public.producto      including all);
create table if not exists demo.venta         (like public.venta         including all);
create table if not exists demo.detalle_venta (like public.detalle_venta including all);

alter table demo.producto      drop constraint if exists producto_categoria_id_fkey;
alter table demo.producto      drop constraint if exists producto_unidad_medida_id_fkey;
alter table demo.detalle_venta drop constraint if exists detalle_venta_venta_id_fkey;
alter table demo.detalle_venta drop constraint if exists detalle_venta_producto_id_fkey;

alter table demo.producto
    add constraint producto_categoria_id_fkey
        foreign key (categoria_id) references demo.categoria(id) on delete restrict,
    add constraint producto_unidad_medida_id_fkey
        foreign key (unidad_medida_id) references demo.unidad_medida(id) on delete restrict;
alter table demo.detalle_venta
    add constraint detalle_venta_venta_id_fkey
        foreign key (venta_id) references demo.venta(id) on delete cascade,
    add constraint detalle_venta_producto_id_fkey
        foreign key (producto_id) references demo.producto(id) on delete restrict;

-- ---------------------------------------------------------------------
-- 2. Seguridad: igual que public (migración 004).
--    Solo el backend (service_role) entra; anon y authenticated, nunca.
-- ---------------------------------------------------------------------
revoke all on schema demo from public, anon, authenticated;
grant usage on schema demo to service_role;
grant all on all tables in schema demo to service_role;
grant all on all sequences in schema demo to service_role;

do $$
declare
    v_tabla text;
begin
    foreach v_tabla in array array['unidad_medida', 'categoria', 'producto', 'venta', 'detalle_venta']
    loop
        execute format('alter table demo.%I enable row level security', v_tabla);
        execute format('revoke all on demo.%I from anon, authenticated', v_tabla);
        execute format('drop policy if exists %I on demo.%I', 'denegar_clientes_' || v_tabla, v_tabla);
        execute format(
            'create policy %I on demo.%I as restrictive for all to anon, authenticated using (false) with check (false)',
            'denegar_clientes_' || v_tabla, v_tabla
        );
    end loop;
end $$;

-- ---------------------------------------------------------------------
-- 3. Funciones de ventas: se COPIAN de las reales (migraciones 002 y 005)
--    cambiando solo el esquema. Así hay una sola versión de la lógica (DRY):
--    si se corrige registrar_venta en public, basta volver a ejecutar este archivo.
-- ---------------------------------------------------------------------
do $$
declare
    v_funcion  text;
    v_original text;
    v_copia    text;
begin
    foreach v_funcion in array array['registrar_venta(jsonb)', 'eliminar_venta(bigint)']
    loop
        v_original := pg_get_functiondef(('public.' || v_funcion)::regprocedure);
        v_copia := replace(v_original, 'FUNCTION public.', 'FUNCTION demo.');
        v_copia := replace(v_copia, 'SET search_path TO ''public''', 'SET search_path TO ''demo''');
        if v_copia not like '%FUNCTION demo.%' or v_copia not like '%search_path TO ''demo''%' then
            raise exception 'No se pudo copiar public.% al esquema demo', v_funcion;
        end if;
        execute v_copia;
        execute format('revoke execute on function demo.%s from public, anon, authenticated', v_funcion);
        execute format('grant execute on function demo.%s to service_role', v_funcion);
    end loop;
end $$;

-- ---------------------------------------------------------------------
-- 4. Datos de ejemplo. reiniciar_datos() borra TODO lo del esquema demo
--    (nunca toca public) y vuelve a cargar el catálogo y dos ventas de hoy.
-- ---------------------------------------------------------------------
create or replace function demo.reiniciar_datos()
returns void
language plpgsql
set search_path = demo
as $$
begin
    truncate demo.detalle_venta, demo.venta, demo.producto, demo.categoria, demo.unidad_medida
        restart identity;

    insert into unidad_medida (nombre, abreviatura) values
        ('Libra', 'lb'), ('Quintal', 'qq'), ('Litro', 'L'), ('Unidad', 'und');

    insert into categoria (nombre) values
        ('Concentrados'), ('Fertilizantes'), ('Agroquímicos'), ('Vitaminas y minerales'),
        ('Antiparasitarios'), ('Herramientas');

    insert into producto (nombre, precio, cantidad, categoria_id, unidad_medida_id)
    select p.nombre, p.precio, p.cantidad, c.id, u.id
      from (values
          ('Concentrado de cerdo inicio (demo)',  12.50, 200, 'Concentrados',          'lb'),
          ('Concentrado de pollo engorde (demo)', 11.00, 150, 'Concentrados',          'lb'),
          ('Concentrado ganadero (demo)',        950.00,   8, 'Concentrados',          'qq'),
          ('Urea 46% (demo)',                     15.00, 300, 'Fertilizantes',         'lb'),
          ('Fertilizante 12-24-12 (demo)',      1100.00,   6, 'Fertilizantes',         'qq'),
          ('Herbicida litro (demo)',             150.00,  12, 'Agroquímicos',          'L'),
          ('Insecticida litro (demo)',           240.00,   5, 'Agroquímicos',          'L'),
          ('Vitamina B12 50 ml (demo)',          190.00,  10, 'Vitaminas y minerales', 'und'),
          ('Ivermectina 50 ml (demo)',           180.00,   7, 'Antiparasitarios',      'und'),
          ('Desparasitante oral (demo)',          95.00,   0, 'Antiparasitarios',      'und'),
          ('Machete 22 pulgadas (demo)',         210.00,   4, 'Herramientas',          'und'),
          ('Lima triangular (demo)',              65.00,   0, 'Herramientas',          'und')
      ) as p(nombre, precio, cantidad, categoria, unidad)
      join categoria c on c.nombre = p.categoria
      join unidad_medida u on u.abreviatura = p.unidad;

    -- Ventas con la misma función que usa la app: descuentan la existencia
    perform registrar_venta(jsonb_build_array(
        jsonb_build_object('producto_id', (select id from producto where nombre like 'Concentrado de cerdo%'), 'cantidad', 25),
        jsonb_build_object('producto_id', (select id from producto where nombre like 'Urea%'), 'cantidad', 10)
    ));
    perform registrar_venta(jsonb_build_array(
        jsonb_build_object('producto_id', (select id from producto where nombre like 'Herbicida%'), 'cantidad', 2)
    ));
end;
$$;

-- Solo se ejecuta desde el SQL Editor (rol postgres); ni la app ni los clientes
revoke execute on function demo.reiniciar_datos() from public, anon, authenticated, service_role;

select demo.reiniciar_datos();

-- Que la API de Supabase (PostgREST) vea el esquema y las funciones nuevas
notify pgrst, 'reload schema';
