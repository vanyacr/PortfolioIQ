# ETL pipeline

```mermaid
flowchart LR
  A["Choose one or more CSV files"] --> B["Detect the source or map columns"]
  B --> C["Normalize strings, dates and decimal values"]
  C --> D["Validate identities, securities and inventory"]
  D --> E["Display preview and findings"]
  E --> F["Confirm and revalidate under account lock"]
  F --> G["Commit trade rows, audit and quarantine"]
  G --> H["Refresh workspace queries and CSV reports"]
```

The browser queues up to 12 CSVs and processes them one file at a time. It holds each selected file locally through preview and submits it again on confirmation. Cancel or clear before confirmation to discard the draft. The web gateway accepts up to 4 MiB per file. FastAPI has a 5 MiB file limit, a 6 MiB request envelope, and a 5,000-record limit per file.

## Canonical mapping

The detector recognizes four synthetic source contracts by normalized headers. It suggests generic matches from a fixed set of aliases when those contracts do not match. The mapper lets the user replace every proposed column and choose the date and numeric conventions. The generic formatter supports comma, dot, space, or underscore grouping conventions as appropriate and explicit BUY/SELL or B/S values.

Fees, owner, ticker, company, sector, date and economics are converted and validated before preview. An external ID is optional. Missing mapped fields are counted per canonical field. Quartz sample unit prices in paise are converted to INR. Records with unsupported currencies or invalid numbers end in quarantine.

## Identities and chronology

The identity key is unique within a user, portfolio, source and identity namespace. With an external ID, its original value becomes the key. Without one, a SHA-256 fingerprint covers owner, ticker, side, quantity, unit price, fee and date. Two external IDs can represent otherwise identical valid fills. Reusing an ID with different economics is a conflict. Distinct no-ID rows with identical fingerprint values are indistinguishable.

Validation checks running inventory by portfolio, owner, source and ticker. Incoming rows sort by trade date and CSV row. Existing same-day records stay ahead of new entries. A backdated sale must leave the whole resulting timeline nonnegative.

## Commit, reversal and privacy

Every commit revalidates against the latest ledger inside an account-serialized PostgreSQL transaction. The run records accepted, rejected, duplicate and missing-row counts. Findings preserve the source row and error metadata without the raw rejected cells. Accepted rows preserve the file name, hash and run linkage. Original CSV documents are not stored.

Reversal removes transactions belonging to a run only when the surviving ledger remains valid. The original audit counts remain and the run gains a reversal timestamp. Files in one queue are independent commits, so a failure in one file does not roll back previously confirmed files.
