"""Stable reports, run-level quality metrics and spreadsheet-safe CSV export."""

import re

import pandas as pd

RUN_QUERY = """
SELECT id AS run_id, COALESCE(source, 'reference_prices') AS source,
       kind, filename, file_sha256, ingested_at, processed, accepted,
       rejected, duplicates, missing_rows
FROM ingestion_runs ORDER BY id DESC
"""

FINDINGS_QUERY = """
SELECT r.id AS run_id, COALESCE(r.source, 'reference_prices') AS source,
       r.filename, r.file_sha256, r.ingested_at, e.source_row, e.disposition,
       e.code, e.message, e.raw_json
FROM validation_errors e JOIN ingestion_runs r ON r.id = e.run_id
ORDER BY r.id DESC, e.source_row
"""

COUNTS = ["processed", "accepted", "rejected", "duplicates", "missing_rows"]
MISSING_FIELDS_QUERY = """
SELECT COALESCE(r.source, 'reference_prices') AS source, m.field,
       SUM(m.missing_count) AS missing_count
FROM missing_field_counts m JOIN ingestion_runs r ON r.id = m.run_id
GROUP BY 1, 2 ORDER BY 1, 3 DESC, 2
"""
FRESHNESS_QUERY = """
SELECT COALESCE(r.source, 'reference_prices') AS source, r.kind,
       MAX(COALESCE(t.transaction_date, p.price_date)) AS latest_accepted_record_date
FROM ingestion_runs r LEFT JOIN transactions t ON t.run_id = r.id
LEFT JOIN reference_prices p ON p.run_id = r.id
GROUP BY 1, 2
"""


def quality_report(runs):
    summary = runs.groupby(["source", "kind"], as_index=False)[COUNTS].sum()
    freshness = runs.groupby(["source", "kind"], as_index=False)["ingested_at"].max()
    summary = summary.merge(freshness, on=["source", "kind"]).rename(columns={"ingested_at": "last_import_utc"})
    summary["completeness_pct"] = 100 * (1 - summary["missing_rows"] / summary["processed"])
    summary["quality_score_pct"] = 100 * summary["accepted"] / summary["processed"]
    return summary


def export_csv(frame):
    safe = frame.copy()

    def escape(value):
        if isinstance(value, str) and re.match(r"^(?:[\t\r\n]|\s*[=+@-])", value):
            return "'" + value
        return value

    for column in safe.select_dtypes(include=["object", "string"]).columns:
        safe[column] = safe[column].map(escape)
    return safe.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")
