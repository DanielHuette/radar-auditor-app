alter table public.jobs add column if not exists run_after timestamptz;

create or replace function public.claim_jobs(p_kind job_kind, p_limit integer) returns setof public.jobs
language sql set search_path = public, pg_temp as $$
  update public.jobs set status = 'running', attempts = attempts + 1, updated_at = now()
  where id in (
    select id from public.jobs
    where kind = p_kind and status = 'queued' and (run_after is null or run_after <= now())
    order by created_at limit p_limit for update skip locked
  )
  returning *;
$$;
