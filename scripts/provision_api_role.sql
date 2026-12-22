-- Run while connected as the isolated project's migration administrator.
-- Then run \password portfolioiq_login interactively and supply the password via DATABASE_URL.
do $$
begin
  if not exists (select 1 from pg_roles where rolname='portfolioiq_login') then
    create role portfolioiq_login login noinherit nobypassrls;
  end if;
end $$;
grant portfolioiq_api to portfolioiq_login;
