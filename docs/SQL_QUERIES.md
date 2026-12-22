# SQL query examples

Queries against private data should run inside the API's verified request transaction. Bind user inputs using driver placeholders.

## Trace a trade to the originating CSV

```sql
select t.id, t.external_id, p.name as portfolio, o.name as owner, t.ticker,
       t.transaction_type, t.transaction_date, r.filename, r.sha256, t.source_row
from transactions t
join portfolios p on (p.user_id, p.id) = (t.user_id, t.portfolio_id)
join portfolio_owners o on (o.user_id, o.portfolio_id, o.id) = (t.user_id, t.portfolio_id, t.owner_id)
left join import_runs r on r.id = t.run_id
where t.id = $1;
```

## Inspect the latest eligible price by ticker

```sql
with eligible as (
    select ticker, price_date, close_price,
           row_number() over (partition by ticker order by price_date desc) as rank
    from reference_prices
    where price_date <= $1
)
select ticker, price_date, close_price
from eligible
where rank = 1
order by ticker;
```

## Audit chronological inventory

```sql
with balances as (
    select id, portfolio_id, owner_id, source, ticker, transaction_date,
           sum(case when transaction_type = 'BUY' then quantity else -quantity end)
               over (partition by portfolio_id, owner_id, source, ticker
                     order by transaction_date, sequence rows unbounded preceding) as running_quantity
    from transactions
)
select * from balances where running_quantity < 0;
```

## Aggregate import quality and freshness

```sql
select source, sum(processed) as processed, sum(accepted) as accepted,
       sum(rejected) as rejected, sum(duplicates) as duplicates,
       round(100.0 * sum(accepted) / nullif(sum(processed), 0), 1) as quality_pct,
       round(100.0 * (sum(processed) - sum(missing)) / nullif(sum(processed), 0), 1) as complete_pct,
       max(created_at) as latest_import
from import_runs
group by source
order by source;
```

The moving-average ledger uses a sequential Decimal replay, so the inventory window above is an independent diagnostic rather than the accounting implementation.
