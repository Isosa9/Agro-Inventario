-- =====================================================================
-- 005_funcion_eliminar_venta.sql
-- Elimina una venta de forma ATÓMICA y DEVUELVE al inventario lo vendido.
-- Es lo contrario de registrar_venta: o se hace todo, o no se hace nada.
--
-- Uso:  select public.eliminar_venta(37);
--
-- Código de error propio (Python lo traduce a VentaNoEncontradaError):
--   AG006  la venta no existe (por ejemplo, ya se había eliminado)
-- =====================================================================

create or replace function public.eliminar_venta(p_venta_id bigint)
returns void
language plpgsql
set search_path = public
as $$
begin
    -- Bloquea la venta: si dos personas la eliminan a la vez, la segunda recibe AG006
    perform 1 from venta where id = p_venta_id for update;
    if not found then
        raise exception 'La venta % no existe', p_venta_id
            using errcode = 'AG006';
    end if;

    -- Bloquea los productos en orden de id, igual que registrar_venta,
    -- para que una venta y una eliminación simultáneas no se bloqueen entre sí
    perform 1
      from producto
     where id in (select producto_id from detalle_venta where venta_id = p_venta_id)
     order by id
       for update;

    -- Devuelve al inventario lo que se había vendido
    update producto p
       set cantidad = p.cantidad + d.cantidad
      from detalle_venta d
     where d.venta_id = p_venta_id
       and p.id = d.producto_id;

    -- Los detalles se borran solos (detalle_venta.venta_id ... on delete cascade)
    delete from venta where id = p_venta_id;
end;
$$;

-- Solo el backend (service_role) puede ejecutar la función
revoke execute on function public.eliminar_venta(bigint) from public;
revoke execute on function public.eliminar_venta(bigint) from anon, authenticated;
grant  execute on function public.eliminar_venta(bigint) to service_role;

-- Que la API de Supabase (PostgREST) vea la función nueva sin esperar
notify pgrst, 'reload schema';
