create table public.request_budgets (
    user_id uuid not null references auth.users(id) on delete cascade,
    bucket text not null check (bucket in ('workspace', 'deletion')),
    minute timestamptz not null,
    requests integer not null check (requests > 0),
    primary key (user_id, bucket)
);

alter table public.request_budgets enable row level security;
alter table public.request_budgets force row level security;
revoke all on public.request_budgets from anon, authenticated, public;
grant select, insert, update on public.request_budgets to portfolioiq_api;
create policy request_budget_owner on public.request_budgets for all to portfolioiq_api
    using ((select public.portfolioiq_request_uid()) = user_id)
    with check ((select public.portfolioiq_request_uid()) = user_id);
