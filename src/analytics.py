"""As-of valuation and moving weighted-average cost accounting."""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np
import pandas as pd

from src.database import LATEST_PRICES_QUERY, TRANSACTION_QUERY, read_frame
from src.ingestion.pipeline import timestamp

ZERO = Decimal(0)
DIMENSIONS = ["owner", "source", "ticker", "company", "sector"]
POSITION_COLUMNS = DIMENSIONS + [
    "quantity", "average_cost", "cost_basis", "gross_purchases", "realized_pl",
    "reference_price", "price_date", "price_run_id", "price_source_row",
    "market_value", "unrealized_pl",
]
SNAPSHOT_QUERY = "SELECT * FROM portfolio_snapshots ORDER BY as_of"


@dataclass
class Position:
    quantity: Decimal = ZERO
    cost: Decimal = ZERO
    purchased: Decimal = ZERO
    realized: Decimal = ZERO


@dataclass
class Valuation:
    positions: pd.DataFrame
    holdings: pd.DataFrame
    metrics: dict = field(default_factory=dict)


def filter_ledger(ledger, *, owners=(), sources=(), sectors=()):
    selected = ledger
    for column, values in (("owner", owners), ("source", sources), ("sector", sectors)):
        if values:
            selected = selected[selected[column].isin(values)]
    return selected


def value_portfolio(ledger, prices, as_of, start=None):
    ledger = ledger[ledger["transaction_date"] <= as_of].sort_values(["transaction_date", "ledger_id"])
    prices = prices[prices["price_date"] <= as_of].sort_values("price_date").drop_duplicates("ticker", keep="last")
    reference = {row.ticker: row for row in prices.itertuples(index=False)}
    positions = defaultdict(Position)
    for row in ledger.itertuples(index=False):
        key = (row.owner, row.source, row.ticker, row.company, row.sector)
        position = positions[key]
        quantity, price = Decimal(str(row.quantity)), Decimal(str(row.unit_price))
        in_period = start is None or row.transaction_date >= start
        if row.transaction_type == "BUY":
            position.cost += quantity * price
            position.quantity += quantity
            if in_period:
                position.purchased += quantity * price
        else:
            if quantity > position.quantity:
                raise ValueError("Ledger contains an oversell. Review historical transactions before valuation.")
            sold_cost = position.cost if quantity == position.quantity else quantity * position.cost / position.quantity
            position.cost -= sold_cost
            position.quantity -= quantity
            if in_period:
                position.realized += quantity * price - sold_cost

    rows = []
    for key, position in positions.items():
        price_row = reference.get(key[2])
        quantity, cost = position.quantity, position.cost
        price = Decimal(str(price_row.close_price)) if price_row is not None else None
        market = quantity * price if price is not None and quantity else None
        rows.append((*key, float(quantity), float(cost / quantity) if quantity else None,
                     float(cost), float(position.purchased), float(position.realized),
                     float(price) if price is not None else None,
                     price_row.price_date if price_row is not None else None,
                     price_row.run_id if price_row is not None else None,
                     price_row.source_row if price_row is not None else None,
                     float(market) if market is not None else None,
                     float(market - cost) if market is not None else None))
    frame = pd.DataFrame(rows, columns=POSITION_COLUMNS)
    holdings = frame[frame["quantity"] > 0].reset_index(drop=True)
    priced = int(holdings["market_value"].notna().sum())
    market_value = float(holdings["market_value"].sum()) if priced == len(holdings) else None
    cost_basis = float(holdings["cost_basis"].sum())
    stock_exposure = holdings.groupby("ticker")["cost_basis"].sum()
    weights = stock_exposure / cost_basis if cost_basis else stock_exposure
    metrics = dict(
        gross_purchases=float(frame["gross_purchases"].sum()), cost_basis=cost_basis,
        market_value=market_value, realized_pl=float(frame["realized_pl"].sum()),
        unrealized_pl=market_value - cost_basis if market_value is not None else None,
        open_positions=len(holdings), priced_positions=priced, transaction_count=len(ledger),
        top_stock_weight=float(weights.max()) if len(weights) else 0.0,
        concentration_hhi=float(np.square(weights).sum()),
    )
    return Valuation(frame, holdings, metrics)


def allocation(valuation, column):
    grouped = valuation.positions.groupby(column, as_index=False)[
        ["cost_basis", "gross_purchases", "realized_pl"]
    ].sum()
    total = grouped["cost_basis"].sum()
    grouped["allocation_pct"] = grouped["cost_basis"] / total * 100 if total else 0.0
    return grouped.sort_values(["cost_basis", column], ascending=[False, True]).reset_index(drop=True)


def owner_breakdown(valuation):
    grouped = allocation(valuation, "owner")
    market, unrealized, coverage, counts = [], [], [], []
    holdings_by_owner = dict(iter(valuation.holdings.groupby("owner", sort=False)))
    for owner in grouped["owner"]:
        positions = holdings_by_owner.get(owner, valuation.holdings.iloc[:0])
        priced = int(positions["market_value"].notna().sum())
        covered = priced == len(positions)
        market.append(float(positions["market_value"].sum()) if covered else None)
        unrealized.append(float(positions["unrealized_pl"].sum()) if covered else None)
        coverage.append(priced)
        counts.append(len(positions))
    grouped["market_value"] = market
    grouped["unrealized_pl"] = unrealized
    grouped["priced_positions"] = coverage
    grouped["open_positions"] = counts
    return grouped


def history(ledger, all_prices, dates):
    rows = []
    for day in sorted(set(dates)):
        metrics = value_portfolio(ledger, all_prices, day).metrics
        rows.append({"as_of": day, **metrics})
    return pd.DataFrame(rows)


def save_snapshot(db, as_of, origin):
    with db.write() as connection:
        ledger = read_frame(connection, TRANSACTION_QUERY)
        eligible = ledger[ledger["transaction_date"] <= as_of]
        if eligible.empty:
            raise ValueError("A snapshot requires at least one trade on or before the selected date.")
        prices = read_frame(connection, LATEST_PRICES_QUERY, (as_of,))
        metrics = value_portfolio(eligible, prices, as_of).metrics
        fields = (
            "cost_basis", "market_value", "realized_pl", "unrealized_pl",
            "open_positions", "priced_positions", "transaction_count",
        )
        result = connection.exec_driver_sql("""
            INSERT INTO portfolio_snapshots (
                as_of, origin, created_at, cost_basis, market_value, realized_pl,
                unrealized_pl, open_positions, priced_positions, transaction_count,
                transaction_watermark, price_watermark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(as_of) DO NOTHING
        """, (as_of, origin, timestamp(), *(metrics[field] for field in fields),
              int(eligible["run_id"].max()), int(prices["run_id"].max()) if not prices.empty else None))
        return result.rowcount == 1
