-- Backend-only notification registration; revoked pairings cascade.
create table if not exists public.tydesk_push_registrations (
  id text primary key references public.tydesk_saved_devices(id) on delete cascade,
  registration_token text not null check (length(registration_token) between 20 and 2048),
  updated_at timestamptz not null default now()
);
alter table public.tydesk_push_registrations enable row level security;
revoke all on public.tydesk_push_registrations from public, anon, authenticated;
grant select, insert, update, delete on public.tydesk_push_registrations to service_role;
