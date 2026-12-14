create or replace function public.link_crm_customer(p_customer_id uuid) returns uuid
language plpgsql security invoker set search_path = public, pg_temp as $$
declare
  v_customer public.customers;
  v_crm_customer uuid;
begin
  perform public.require_admin();
  select * into v_customer from public.customers c where c.id = p_customer_id for update;
  if not found then
    raise exception 'Kunde nicht gefunden.' using errcode = 'P0002';
  end if;
  if v_customer.crm_customer_id is not null then
    return v_customer.crm_customer_id;
  end if;

  if btrim(v_customer.city) = ''
     or lower(btrim(v_customer.name)) = coalesce(public.website_host(v_customer.website), '') then
    return null;
  end if;
  select min(cc.id::text)::uuid into v_crm_customer from crm.customers cc
  where lower(btrim(cc.name)) = lower(btrim(v_customer.name))
    and lower(btrim(cc.city)) = lower(btrim(v_customer.city))
  having count(*) = 1;
  if v_crm_customer is null then
    select min(cc.id::text)::uuid into v_crm_customer from crm.customers cc
    where lower(btrim(cc.name)) = lower(btrim(v_customer.name)) and btrim(cc.city) = ''
    having count(*) = 1;
    update crm.customers set city = btrim(v_customer.city) where id = v_crm_customer;
  end if;
  if v_crm_customer is null then
    insert into crm.customers (name, city, source)
    values (left(btrim(v_customer.name), 200), btrim(v_customer.city), 'radarauditor')
    returning id into v_crm_customer;
  end if;
  update public.customers set crm_customer_id = v_crm_customer where id = v_customer.id;
  return v_crm_customer;
end $$;

revoke all on function public.link_crm_customer(uuid) from public, anon;
grant execute on function public.link_crm_customer(uuid) to authenticated, service_role;
