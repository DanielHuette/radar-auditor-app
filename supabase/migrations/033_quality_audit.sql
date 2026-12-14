alter table public.audits add column if not exists audit_type text not null default 'visibility';
alter table public.audits drop constraint if exists audits_audit_type_check;
alter table public.audits add constraint audits_audit_type_check
  check (audit_type in ('visibility', 'quality'));

create table if not exists public.quality_answers (
  audit_id uuid not null references public.audits (id) on delete cascade,
  check_id text not null check (check_id ~ '^[a-z]\d+$'),
  answer text not null check (answer in ('ja', 'nein', 'nicht_pruefbar')),
  note text not null default '' check (length(note) <= 1000),
  answered_at timestamptz not null default now(),
  primary key (audit_id, check_id)
);

alter table public.quality_answers enable row level security;
drop policy if exists reader_select on public.quality_answers;
drop policy if exists admin_write on public.quality_answers;
create policy reader_select on public.quality_answers for select to authenticated using (true);
create policy admin_write on public.quality_answers for all to authenticated
  using (public.is_admin()) with check (public.is_admin());

grant select, insert, update, delete on public.quality_answers to authenticated;
revoke all on public.quality_answers from anon;
revoke all on public.quality_answers from radar_worker;
grant select on public.quality_answers to radar_worker;
drop policy if exists radar_worker_all on public.quality_answers;
create policy radar_worker_all on public.quality_answers for all to radar_worker
  using (true) with check (true);

drop function if exists public.queue_field_audit(uuid, text[]);
create or replace function public.queue_field_audit(
  p_customer_id uuid, p_disabled_checks text[], p_audit_type text default 'visibility'
) returns uuid
language plpgsql set search_path = public, pg_temp as $$
declare
  v_audit uuid;
begin
  perform public.require_admin();
  if p_audit_type is null or p_audit_type not in ('visibility', 'quality') then
    raise exception 'Unbekannte Art des Audits: %', coalesce(p_audit_type, 'leer') using errcode = '22023';
  end if;
  insert into public.audits (customer_id, kind, disabled_checks, audit_type)
  values (p_customer_id, 'remote', p_disabled_checks, p_audit_type)
  returning id into v_audit;
  insert into public.jobs (kind, customer_id, audit_id) values ('collect', p_customer_id, v_audit);
  return v_audit;
end $$;

drop function if exists public.start_field_audit(text, text, text, text, text[], jsonb, text[]);
create or replace function public.start_field_audit(
  p_website text,
  p_name text default null,
  p_city text default null,
  p_industry text default null,
  p_keywords text[] default '{}',
  p_competitors jsonb default '[]',
  p_disabled_checks text[] default '{}',
  p_audit_type text default 'visibility'
) returns uuid
language plpgsql set search_path = public, pg_temp as $$
declare
  v_host text := public.website_host(p_website);
  v_name text := btrim(coalesce(p_name, ''));
  v_city text := btrim(coalesce(p_city, ''));
  v_disabled_checks text[];
  v_saved record;
begin
  perform public.require_admin();
  if v_host is null then
    raise exception 'Website fehlt.' using errcode = '22023';
  end if;
  if p_competitors is not null and jsonb_typeof(p_competitors) <> 'array' then
    raise exception 'Wettbewerber müssen eine Liste sein.' using errcode = '22023';
  end if;
  v_disabled_checks := public.normalize_field_audit_selection(p_disabled_checks);

  select * into v_saved from public.save_field_audit_customer(
    p_website, v_host, v_name, v_city, btrim(coalesce(p_industry, '')));
  perform public.link_crm_customer(v_saved.customer_id);
  perform public.place_field_audit_location(
    v_saved.customer_id, v_host, v_name, v_city, v_saved.old_name, v_saved.old_city, v_saved.corrected);
  if v_saved.corrected then
    perform public.follow_field_audit_correction(
      v_saved.customer_id, v_saved.crm_customer_id, v_city, v_saved.old_name, v_saved.old_city);
  end if;
  perform public.move_field_audit_keywords(v_saved.customer_id, '', v_saved.city);
  perform public.add_field_audit_keywords(v_saved.customer_id, v_saved.city, p_keywords);
  perform public.add_field_audit_competitors(v_saved.customer_id, p_competitors);
  return public.queue_field_audit(v_saved.customer_id, v_disabled_checks, p_audit_type);
end $$;

create or replace function public.queue_monthly_audit(p_crm_customer uuid) returns uuid
language plpgsql set search_path = public, pg_temp as $$
declare
  v_customer uuid;
  v_kind public.audit_kind;
  v_disabled_checks text[];
  v_audit uuid;
begin
  perform public.require_admin();
  select c.id into v_customer from public.customers c
  where c.crm_customer_id = p_crm_customer order by c.created_at limit 1;
  if not found then
    raise exception 'Zu diesem Kunden gibt es noch keine Prüfung.' using errcode = 'P0002';
  end if;
  select case when coalesce(ca.google_business_profile_granted, false) then 'with_access'
              else 'remote' end::public.audit_kind
  into v_kind
  from (select v_customer as id) c left join public.customer_access ca on ca.customer_id = c.id;
  select a.disabled_checks into v_disabled_checks from public.audits a
  where a.customer_id = v_customer and a.audit_type = 'visibility' order by a.requested_at desc limit 1;
  insert into public.audits (customer_id, kind, disabled_checks, purpose, audit_type)
  values (v_customer, v_kind, coalesce(v_disabled_checks, '{}'), 'monthly', 'visibility')
  returning id into v_audit;
  insert into public.jobs (kind, customer_id, audit_id) values ('collect', v_customer, v_audit);
  return v_audit;
end $$;

revoke all on function public.queue_field_audit(uuid, text[], text) from public, anon;
revoke all on function public.start_field_audit(text, text, text, text, text[], jsonb, text[], text) from public, anon;
grant execute on function public.queue_field_audit(uuid, text[], text) to authenticated, service_role;
grant execute on function public.start_field_audit(text, text, text, text, text[], jsonb, text[], text) to authenticated, service_role;

alter function public.queue_field_audit(uuid, text[], text) owner to postgres;
alter function public.start_field_audit(text, text, text, text, text[], jsonb, text[], text) owner to postgres;
