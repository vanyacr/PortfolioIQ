"""Stateless synthetic portfolios. A practice load changes only that response."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from src.ingestion.adapters import ADAPTERS

from .ingestion import batch_counts, checked_batch, parse_prices, parse_trades

SAMPLES = Path(__file__).resolve().parents[3] / "data" / "samples"
DEMO_DATE = date(2025, 12, 31)
DEMO_PORTFOLIOS = (
    ("Long-term growth", "sage", "chart"),
    ("Family portfolio", "lavender", "users"),
    ("Practice imports", "peach", "wallet"),
)


def demo_id(value):
    return uuid5(NAMESPACE_URL, f"portfolioiq:demo:{value}")


@lru_cache(maxsize=16)
def demo_data(practice):
    portfolios = [
        {"id": demo_id(name), "name": name, "color": color, "icon": icon, "archived_at": None}
        for name, color, icon in DEMO_PORTFOLIOS
    ]
    ledger, audit, errors = [], [], []
    for index, source in enumerate(ADAPTERS):
        for portfolio in (portfolios[index % 2], *([portfolios[2]] if source in practice else [])):
            filename = f"synthetic_{source}_trades.csv"
            payload = (SAMPLES / filename).read_bytes()
            name, count, parsed, findings = parse_trades(payload, portfolio["id"], {})
            existing = [row for row in ledger if row["portfolio_id"] == portfolio["id"]]
            accepted, findings = checked_batch(parsed, findings, existing, {})
            run_id = demo_id(f"{portfolio['id']}:{source}")
            created_at = f"2025-12-{28 + index:02d}T12:00:00Z"
            for row in accepted:
                ledger.append({
                    **row, "id": demo_id(f"{run_id}:{row['source_row']}"), "run_id": run_id,
                    "portfolio_name": portfolio["name"], "filename": filename, "ingestion_at": created_at,
                })
            for row in findings:
                errors.append({**row, "run_id": run_id, "filename": filename, "source": name, "created_at": created_at})
            audit.append({"id": run_id, "portfolio_id": portfolio["id"], "filename": filename,
                          "source": name, "created_at": created_at, "reversed_at": None,
                          **batch_counts(count, accepted, findings)})
    prices, _ = parse_prices((SAMPLES / "synthetic_reference_prices.csv").read_bytes())
    return portfolios, ledger, prices, list(reversed(audit)), errors
