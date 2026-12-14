do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'radar_worker') then
    create role radar_worker nologin noinherit;
  end if;
end $$;

grant radar_worker to authenticator;
grant usage on schema public, crm, storage to radar_worker;

do $$
declare
  grants constant text[][] := array[
    ['public', 'settings', 'select, insert, update'],
    ['public', 'customers', 'select, update'],
    ['public', 'locations', 'select, insert, update'],
    ['public', 'competitors', 'select'],
    ['public', 'keywords', 'select, insert, update'],
    ['public', 'customer_access', 'select'],
    ['public', 'audits', 'select, insert, update'],
    ['public', 'audit_events', 'select, insert, delete'],
    ['public', 'check_results', 'select, insert, update, delete'],
    ['public', 'findings', 'select, insert, update, delete'],
    ['public', 'rankings', 'select, insert, update'],
    ['public', 'jobs', 'select, insert, update'],
    ['public', 'events', 'select, insert, update'],
    ['public', 'documents', 'select, insert, update'],
    ['public', 'audit_costs', 'select, insert, update'],
    ['public', 'audit_estimates', 'select, insert, update'],
    ['public', 'optimization_changes', 'select, insert, update, delete'],
    ['public', 'source_usage', 'select, insert, update'],
    ['public', 'prospect_searches', 'select, update'],
    ['public', 'prospect_results', 'select, insert, update, delete'],
    ['crm', 'customers', 'select, insert, update'],
    ['crm', 'quotes', 'select'],
    ['crm', 'quote_items', 'select'],
    ['crm', 'orders', 'select'],
    ['crm', 'products', 'select'],
    ['crm', 'subscriptions', 'select']
  ];
  entry text[];
begin
  foreach entry slice 1 in array grants loop
    execute format('revoke all on %I.%I from radar_worker', entry[1], entry[2]);
    execute format('grant %s on %I.%I to radar_worker', entry[3], entry[1], entry[2]);
    execute format('drop policy if exists radar_worker_all on %I.%I', entry[1], entry[2]);
    execute format(
      'create policy radar_worker_all on %I.%I for all to radar_worker using (true) with check (true)',
      entry[1], entry[2]);
  end loop;
end $$;

grant execute on function
  public.add_audit_cost(uuid, text, text, integer, numeric, bigint, bigint),
  public.add_source_cost(text, numeric),
  public.source_month_cost(text),
  public.consume_source_quota(text, integer),
  public.claim_jobs(public.job_kind, integer),
  public.claim_audit_job(uuid, public.job_kind[]),
  public.claim_prospect_search(),
  public.finish_prospect_search(uuid, jsonb, text),
  public.fail_prospect_search(uuid, text),
  public.link_crm_customer(uuid),
  public.queue_monthly_service(uuid),
  public.purge_prospect_searches(),
  public.prospect_cache_hours(),
  public.prospect_objected(text, text, text, text),
  public.website_host(text)
to radar_worker;

create or replace function public.require_admin() returns void
language plpgsql stable set search_path = public, pg_temp as $$
begin
  if current_user not in ('postgres', 'service_role', 'radar_worker') and not public.is_admin() then
    raise exception 'Nur der Administrator darf das.' using errcode = '42501';
  end if;
end $$;

alter function crm.on_radar_audit_finished() security definer;
alter function crm.on_radar_event() security definer;
alter function public.on_order_progress() security definer;

grant select on storage.buckets to radar_worker;
drop policy if exists radar_worker_buckets on storage.buckets;
create policy radar_worker_buckets on storage.buckets for select to radar_worker
  using (id in ('raw', 'reports', 'documents'));
grant select, insert, update on storage.objects to radar_worker;
drop policy if exists radar_worker_objects on storage.objects;
create policy radar_worker_objects on storage.objects for all to radar_worker
  using (bucket_id in ('raw', 'reports', 'documents'))
  with check (bucket_id in ('raw', 'reports', 'documents'));
