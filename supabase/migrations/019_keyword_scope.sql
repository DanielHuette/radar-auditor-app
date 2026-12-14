alter table public.keywords add column if not exists scope text not null default 'local';
alter table public.keywords drop constraint if exists keywords_scope_check;
alter table public.keywords add constraint keywords_scope_check check (scope in ('local', 'nationwide'));
