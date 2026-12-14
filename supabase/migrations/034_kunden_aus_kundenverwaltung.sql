create or replace function public.radar_kundenliste()
returns table (crm_kunde uuid, name text, webseite text, ort text, branche text, radar_kunde uuid)
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
begin
  perform public.require_admin();
  return query
    select c.id, c.name,
           coalesce(r.website, substring(c.notes from 'Webseite:\s*(https?://\S+)')),
           c.city,
           coalesce(r.industry, btrim(substring(c.notes from 'Branche:\s*([^.\n]+)'))),
           r.id
    from crm.customers c
    left join lateral (select * from public.customers p where p.crm_customer_id = c.id order by p.created_at limit 1) r on true
    order by c.name;
end $$;

create or replace function public.radar_kunde_aus_crm(p_crm_kunde uuid)
returns uuid
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $$
declare
  v_kunde uuid;
  v_quelle crm.customers;
begin
  perform public.require_admin();
  select id into v_kunde from public.customers where crm_customer_id = p_crm_kunde order by created_at limit 1;
  if v_kunde is not null then
    return v_kunde;
  end if;
  select * into v_quelle from crm.customers where id = p_crm_kunde;
  if not found then
    raise exception 'Kunde % fehlt in der Kundenverwaltung', p_crm_kunde using errcode = 'P0002';
  end if;
  insert into public.customers (name, website, industry, city, crm_customer_id)
  values (
    v_quelle.name,
    substring(v_quelle.notes from 'Webseite:\s*(https?://\S+)'),
    coalesce(nullif(btrim(substring(v_quelle.notes from 'Branche:\s*([^.\n]+)')), ''), 'unbekannt'),
    coalesce(nullif(btrim(v_quelle.city), ''), 'unbekannt'),
    p_crm_kunde
  )
  returning id into v_kunde;
  return v_kunde;
end $$;

revoke all on function public.radar_kundenliste() from public, anon;
revoke all on function public.radar_kunde_aus_crm(uuid) from public, anon;
grant execute on function public.radar_kundenliste() to authenticated;
grant execute on function public.radar_kunde_aus_crm(uuid) to authenticated;
