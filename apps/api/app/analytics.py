"""Moving-average cost accounting in Decimal, independent of persistence and UI."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

import numpy as np
import pandas as pd

from .market import FRESHNESS_DAYS, eligible_closes

ZERO = Decimal("0")


class AccountingError(ValueError):
    pass


def position_key(row):
    return row["portfolio_id"], row["owner"], row["source"], row["ticker"]


def require_chronology(trades):
    quantities = defaultdict(Decimal)
    for row in sorted(trades, key=lambda r: (r["transaction_date"], r["sequence"])):
        key = position_key(row)
        quantities[key] += row["quantity"] if row["transaction_type"] == "BUY" else -row["quantity"]
        if quantities[key] < 0:
            raise AccountingError(f"{row['ticker']} sell on {row['transaction_date']} exceeds available quantity "
                                  "for this portfolio, owner and source.")


@dataclass
class Position:
    quantity: Decimal = ZERO
    cost: Decimal = ZERO
    buys: Decimal = ZERO
    pnl: Decimal = ZERO

    def apply(self, trade, in_period):
        quantity = trade["quantity"]
        gross = quantity * trade["unit_price"]
        fee = trade["fees"]
        if trade["transaction_type"] == "BUY":
            self.quantity += quantity
            self.cost += gross + fee
            self.buys += gross if in_period else ZERO
            return
        if self.quantity < quantity:
            raise AccountingError("Ledger contains a negative holding.")
        removed = self.cost if quantity == self.quantity else self.cost * quantity / self.quantity
        self.cost -= removed
        self.quantity -= quantity
        self.pnl += gross - fee - removed if in_period else ZERO


def summarize(trades, prices, as_of, start=None, portfolio_count=0):
    with localcontext() as context:
        context.prec = 42
        return _summarize(trades, prices, as_of, start, portfolio_count)


def _summarize(trades, prices, as_of, start, portfolio_count):
    positions = {}
    reference = eligible_closes(prices, as_of)
    activity = defaultdict(lambda: {"purchases": ZERO, "proceeds": ZERO})
    for trade in sorted(trades, key=lambda r: (r["transaction_date"], r["sequence"])):
        day = trade["transaction_date"]
        if day > as_of:
            break
        key = position_key(trade)
        descriptor, position = positions.setdefault(key, (trade, Position()))
        in_period = start is None or day >= start
        position.apply(trade, in_period)
        if in_period:
            month = day.strftime("%Y-%m")
            field = "purchases" if trade["transaction_type"] == "BUY" else "proceeds"
            activity[month][field] += trade["quantity"] * trade["unit_price"]

    open_rows, closed_rows = [], []
    for descriptor, position in positions.values():
        row = {key: descriptor[key] for key in ("owner", "portfolio_id", "portfolio_name", "source",
                                                 "ticker", "company", "sector")}
        row.update(gross_purchases=position.buys, realized_pl=position.pnl, cost_basis=position.cost,
                   quantity=position.quantity)
        if not position.quantity:
            closed_rows.append(row)
            continue
        price = reference.get(row["ticker"])
        value = position.quantity * price["close_price"] if price else None
        row.update(
            average_cost=(position.cost / position.quantity).quantize(Decimal(".00000001")),
            reference_price=price["close_price"] if price else None,
            price_date=price["price_date"] if price else None,
            price_age_days=(as_of - price["price_date"]).days if price else None,
            market_value=value, unrealized_pl=value - position.cost if value is not None else None,
        )
        open_rows.append(row)
    open_rows.sort(key=lambda row: (-row["cost_basis"], row["ticker"], row["owner"], row["source"]))
    cost = sum((row["cost_basis"] for row in open_rows), ZERO)
    priced = sum(row["market_value"] is not None for row in open_rows)
    market = sum((row["market_value"] for row in open_rows), ZERO) if priced == len(open_rows) else None
    for row in open_rows:
        row["allocation_pct"] = row["cost_basis"] / cost * 100 if cost else ZERO

    allocations = {field: groups(open_rows, field) for field in ("ticker", "sector", "portfolio_name", "source")}
    weights = [float(row["cost_basis"] / cost) for row in allocations["ticker"]] if cost else []
    metrics = {
        "gross_purchases": sum((row["gross_purchases"] for row in open_rows + closed_rows), ZERO),
        "cost_basis": cost, "market_value": market,
        "realized_pl": sum((row["realized_pl"] for row in open_rows + closed_rows), ZERO),
        "unrealized_pl": market - cost if market is not None else None,
        "holdings_count": len(open_rows), "portfolio_count": portfolio_count,
        "priced_count": priced,
        "stale_count": sum(row["price_age_days"] is not None and row["price_age_days"] > FRESHNESS_DAYS for row in open_rows),
        "hhi": float(np.square(weights).sum()),
        "largest_ticker_pct": max(weights, default=0) * 100,
    }
    return {
        "as_of": as_of, "currency": "INR", "metrics": metrics, "holdings": open_rows,
        "allocations": allocations, "owners": owner_groups(open_rows, closed_rows),
        "activity": [{"month": month, **values} for month, values in sorted(activity.items())],
    }


def groups(rows, field):
    if not rows:
        return []
    frame = pd.DataFrame(rows, columns=[field, "cost_basis"])
    result = frame.groupby(field, sort=True, as_index=False)["cost_basis"].sum()
    return [{"name": row[0], "cost_basis": row[1]}
            for row in result.sort_values("cost_basis", ascending=False, kind="stable").itertuples(index=False, name=None)]


def owner_groups(open_rows, closed_rows):
    owners = defaultdict(list)
    for row in open_rows + closed_rows:
        owners[row["owner"]].append(row)
    result = []
    for owner, rows in sorted(owners.items()):
        open_positions = [row for row in rows if row["quantity"]]
        fully_priced = all(row["market_value"] is not None for row in open_positions)
        result.append({
            "owner": owner, "cost_basis": sum((row["cost_basis"] for row in rows), ZERO),
            "realized_pl": sum((row["realized_pl"] for row in rows), ZERO),
            "gross_purchases": sum((row["gross_purchases"] for row in rows), ZERO),
            "market_value": sum((row["market_value"] for row in open_positions), ZERO) if fully_priced else None,
            "unrealized_pl": sum((row["unrealized_pl"] for row in open_positions), ZERO) if fully_priced else None,
        })
    return result


def history(trades, prices, as_of, start=None):
    if not trades:
        return []
    first = max(start or min(row["transaction_date"] for row in trades), date(1900, 1, 1))
    if first > as_of:
        return []
    frequency = "ME" if (as_of - first).days <= 1096 else "QE"
    dates = pd.date_range(first, as_of, freq=frequency).date.tolist()
    step = max(1, (len(dates) + 35) // 36)
    result = []
    for day in sorted({first, *dates[::step], as_of}):
        snapshot = summarize(trades, prices, day)
        ticker_groups = snapshot["allocations"]["ticker"]
        metrics = snapshot["metrics"]
        result.append({
            "as_of": day, "largest_ticker": ticker_groups[0]["name"] if ticker_groups else None,
            **{field: metrics[field] for field in ("cost_basis", "market_value", "realized_pl", "largest_ticker_pct")},
        })
    return result
