-- Run once in SQL Editor. No access for browser/anon/authenticated roles.
create table if not exists public.tara_watches (
 id uuid primary key default gen_random_uuid(),
 params jsonb not null,
 target numeric not null check(target > 0),
 enabled boolean not null default true,
 created_at timestamptz not null default now()
);
create table if not exists public.tara_prices (
 id bigint generated always as identity primary key,
 watch_id uuid not null references public.tara_watches(id) on delete cascade,
 observed_at timestamptz not null default now(),
 price numeric check(price >= 0),
 status text not null check(status in ('ok','empty','error'))
);
create index if not exists tara_prices_watch_time on public.tara_prices(watch_id, observed_at desc);
alter table public.tara_watches enable row level security;
alter table public.tara_prices enable row level security;
revoke all on public.tara_watches, public.tara_prices from anon, authenticated, public;
grant select,insert,update,delete on public.tara_watches, public.tara_prices to service_role;
grant usage,select on sequence public.tara_prices_id_seq to service_role;

-- TF-W01.1: explicit public snapshots; server-only access.
create table if not exists public.tara_public_snapshots (
 kind text primary key check(kind in ('flights','products')),
 payload jsonb not null
);
alter table public.tara_public_snapshots enable row level security;
revoke all on public.tara_public_snapshots from anon, authenticated, public;
grant select,insert,update,delete on public.tara_public_snapshots to service_role;
