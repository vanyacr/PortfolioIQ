-- Supabase supplies auth.users plus the anon/authenticated roles. The API request role never owns tables.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'portfolioiq_api') then
    create role portfolioiq_api nologin noinherit nobypassrls;
  end if;
end $$;

create table public.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null check (char_length(display_name) between 1 and 80),
  purpose text not null check (purpose in ('personal','family','multiple')),
  currency char(3) not null default 'INR' check (currency = 'INR'),
  market text not null default 'India' check (market = 'India'),
  onboarding_complete boolean not null default true,
  created_at timestamptz not null default now()
);

create table public.portfolios (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null check (char_length(name) between 1 and 80),
  color text not null check (color in ('sage','lavender','peach','blue','butter')),
  icon text not null check (icon in ('wallet','chart','users','briefcase')),
  archived_at timestamptz,
  created_at timestamptz not null default now(),
  unique (user_id, id)
);
create unique index active_portfolio_name on public.portfolios(user_id, lower(name))
  where archived_at is null;

create table public.portfolio_owners (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  portfolio_id uuid not null,
  name text not null check (char_length(name) between 1 and 120),
  foreign key (user_id, portfolio_id) references public.portfolios(user_id, id) on delete cascade,
  unique (user_id, portfolio_id, name),
  unique (user_id, portfolio_id, id)
);

create table public.securities (
  user_id uuid not null references auth.users(id) on delete cascade,
  ticker text not null check (ticker ~ '^[A-Z0-9][A-Z0-9&.-]{0,19}$'),
  company text not null check (char_length(company) between 1 and 120),
  sector text not null check (char_length(sector) between 1 and 120),
  primary key (user_id, ticker)
);

create table public.import_runs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  portfolio_id uuid not null,
  filename text not null,
  sha256 char(64) not null,
  source text not null,
  processed integer not null check (processed > 0),
  accepted integer not null check (accepted >= 0),
  rejected integer not null check (rejected >= 0),
  duplicates integer not null check (duplicates >= 0),
  missing integer not null check (missing between 0 and processed),
  created_at timestamptz not null default now(),
  reversed_at timestamptz,
  check (processed = accepted + rejected + duplicates),
  foreign key (user_id, portfolio_id) references public.portfolios(user_id, id) on delete cascade,
  unique (user_id, portfolio_id, id)
);
create index latest_imports on public.import_runs(user_id, portfolio_id, created_at desc);

create table public.import_errors (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  portfolio_id uuid not null,
  run_id uuid not null,
  source_row integer not null check (source_row > 0),
  disposition text not null check (disposition in ('rejected','duplicate')),
  code text not null,
  message text not null,
  missing_fields text[] not null default '{}',
  foreign key (user_id, portfolio_id, run_id) references public.import_runs(user_id, portfolio_id, id) on delete cascade,
  unique (run_id, source_row)
);

create table public.transactions (
  id uuid primary key default gen_random_uuid(),
  sequence bigint generated always as identity unique,
  user_id uuid not null,
  portfolio_id uuid not null,
  owner_id uuid not null,
  ticker text not null,
  source text not null check (char_length(source) between 1 and 80),
  transaction_type text not null check (transaction_type in ('BUY','SELL')),
  quantity numeric(18,6) not null check (quantity > 0),
  unit_price numeric(20,8) not null check (unit_price > 0),
  fees numeric(20,8) not null default 0 check (fees >= 0),
  currency char(3) not null default 'INR' check (currency = 'INR'),
  transaction_date date not null,
  ingestion_at timestamptz not null default now(),
  external_id text,
  identity_kind text not null check (identity_kind in ('external','fingerprint','manual')),
  identity_key text not null,
  run_id uuid,
  source_row integer,
  foreign key (user_id, portfolio_id) references public.portfolios(user_id, id) on delete cascade,
  foreign key (user_id, portfolio_id, owner_id) references public.portfolio_owners(user_id, portfolio_id, id) on delete cascade,
  foreign key (user_id, ticker) references public.securities(user_id, ticker) on delete cascade,
  foreign key (user_id, portfolio_id, run_id) references public.import_runs(user_id, portfolio_id, id),
  unique (user_id, portfolio_id, source, identity_kind, identity_key),
  unique (run_id, source_row),
  check ((run_id is null and source_row is null) or (run_id is not null and source_row > 0)),
  check (transaction_type <> 'SELL' or fees <= quantity * unit_price)
);
create index chronological_ledger on public.transactions(user_id, portfolio_id, transaction_date, sequence);
create index position_ledger on public.transactions(user_id, portfolio_id, owner_id, source, ticker, transaction_date, sequence);

create table public.reference_prices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  ticker text not null,
  price_date date not null,
  close_price numeric(20,8) not null check (close_price > 0),
  currency char(3) not null default 'INR' check (currency = 'INR'),
  origin text not null check (origin in ('manual','csv')),
  filename text,
  file_sha256 char(64),
  source_row integer,
  created_at timestamptz not null default now(),
  foreign key (user_id, ticker) references public.securities(user_id, ticker) on delete cascade,
  unique (user_id, ticker, price_date)
);

create table public.portfolio_snapshots (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  portfolio_id uuid,
  as_of date not null,
  metrics jsonb not null,
  created_at timestamptz not null default now(),
  foreign key (user_id) references auth.users(id) on delete cascade,
  foreign key (user_id, portfolio_id) references public.portfolios(user_id, id) on delete cascade
);
create unique index consolidated_snapshot on public.portfolio_snapshots(user_id, as_of) where portfolio_id is null;
create unique index scoped_snapshot on public.portfolio_snapshots(user_id, portfolio_id, as_of) where portfolio_id is not null;

create table public.audit_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  event text not null,
  resource_id uuid,
  created_at timestamptz not null default now()
);
create index audit_history on public.audit_events(user_id, created_at desc);

grant usage on schema public to portfolioiq_api;

create function public.portfolioiq_request_uid() returns uuid
language sql stable set search_path = pg_catalog
return nullif(current_setting('request.jwt.claim.sub', true), '')::uuid;
revoke all on function public.portfolioiq_request_uid() from public;
grant execute on function public.portfolioiq_request_uid() to portfolioiq_api;

do $$
declare table_name text;
begin
  foreach table_name in array array['profiles','portfolios','portfolio_owners','securities',
    'import_runs','import_errors','transactions','reference_prices','portfolio_snapshots','audit_events']
  loop
    execute format('alter table public.%I enable row level security', table_name);
    execute format('alter table public.%I force row level security', table_name);
    execute format('revoke all on table public.%I from anon, authenticated, public', table_name);
    execute format('create policy owner_select on public.%I for select to portfolioiq_api using ((select public.portfolioiq_request_uid()) = user_id)', table_name);
    execute format('create policy owner_insert on public.%I for insert to portfolioiq_api with check ((select public.portfolioiq_request_uid()) = user_id)', table_name);
    execute format('create policy owner_update on public.%I for update to portfolioiq_api using ((select public.portfolioiq_request_uid()) = user_id) with check ((select public.portfolioiq_request_uid()) = user_id)', table_name);
    execute format('create policy owner_delete on public.%I for delete to portfolioiq_api using ((select public.portfolioiq_request_uid()) = user_id)', table_name);
    execute format('grant select, insert on public.%I to portfolioiq_api', table_name);
  end loop;
end $$;

grant update on public.profiles, public.portfolios, public.portfolio_owners, public.import_runs to portfolioiq_api;
grant update, delete on public.transactions to portfolioiq_api;
grant usage on sequence public.transactions_sequence_seq to portfolioiq_api;
