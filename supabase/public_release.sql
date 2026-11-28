-- TF-W01.1: explicit public snapshots; server-only access.
create table if not exists public.tara_public_snapshots (
 kind text primary key check(kind in ('flights','products')),
 payload jsonb not null
);
alter table public.tara_public_snapshots enable row level security;
revoke all on public.tara_public_snapshots from anon, authenticated, public;
grant select,insert,update,delete on public.tara_public_snapshots to service_role;
