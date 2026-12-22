# Data dictionary

| Table | Fields and definitions |
| --- | --- |
| `profiles` | `user_id` references Supabase Auth. `display_name`, `purpose`, INR `currency`, India `market` and `onboarding_complete` hold onboarding preferences |
| `portfolios` | UUID `id`, `user_id`, `name`, display `color` and `icon`, UTC `created_at`, nullable `archived_at` |
| `portfolio_owners` | UUID `id`, `user_id`, `portfolio_id`, owner/account `name`. These records are labels within an account |
| `securities` | Per-user normalized `ticker`, canonical `company` and `sector`. Composite key `(user_id, ticker)` |
| `transactions` | UUID `id`, chronological tie-breaker `sequence`, `user_id`, `portfolio_id`, `owner_id`, `source`, `ticker`, `transaction_type`, `quantity`, `unit_price`, `fees`, `currency`, `transaction_date`, `ingestion_at`, `external_id`, `identity_kind`, `identity_key`, optional `run_id` and `source_row` |
| `import_runs` | UUID `id`, `user_id`, `portfolio_id`, `source`, original `filename`, file `sha256`, `processed`, `accepted`, `rejected`, `duplicates`, `missing`, UTC `created_at`, nullable `reversed_at` |
| `import_errors` | Run and portfolio ownership, CSV `source_row`, `disposition`, `code`, `message`, canonical `missing_fields` |
| `reference_prices` | User, ticker, `price_date`, positive numeric `close_price`, INR `currency`, `origin`, optional file and row lineage |
| `portfolio_snapshots` | User, optional `portfolio_id`, `as_of`, stored `metrics`, UTC `created_at` |
| `audit_events` | User, `event`, optional resource UUID, audit timestamp |

## Trade and price contracts

`quantity` uses up to six decimal places. `unit_price`, `fees`, and `close_price` use up to eight in storage. All economics are in INR. Quartz's sample source quotes unit prices in paise and the adapter divides by 100. The canonical type is BUY or SELL. Dates are business dates and ingestion timestamps are UTC.

An imported transaction retains its original CSV record position, measured as the last physical line in the record including the header. A multiline quoted cell can therefore span multiple lines. Manually entered transactions use an independent UUID identity and have no CSV run or source row.

## Dashboard and data quality

| Metric | Definition |
| --- | --- |
| Gross purchases | Trade consideration for buys in the period, exclusive of fees |
| Open cost basis | Remaining buy consideration and buy fees after removing costs sold |
| Average cost | Open cost divided by open quantity |
| Reference value | Open quantity × latest eligible dated close, with complete aggregate coverage |
| Realized P/L | Sale proceeds less fees and removed moving-average cost |
| Unrealized P/L | Reference value less open cost |
| Allocation | Group open cost divided by total selected open cost |
| HHI | Sum of squared ticker cost shares on a scale from 0 to 1 |
| Stale price | Latest eligible close is more than seven calendar days older than valuation date |
| Quality score | Accepted / processed × 100 |
| Completeness | (Processed − rows with missing required values) / processed × 100 |
| Import freshness | UTC timestamp of the most recent import for a source |

The exports include generation time and reporting currency. Missing amounts use empty cells. Text beginning with a spreadsheet formula prefix is escaped before export.
