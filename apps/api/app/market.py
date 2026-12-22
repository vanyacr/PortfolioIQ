"""Resolve dated manual, CSV or synthetic closes through one valuation contract."""

from datetime import datetime
from zoneinfo import ZoneInfo

FRESHNESS_DAYS = 7
MARKET_TIMEZONE = ZoneInfo("Asia/Kolkata")


def market_today():
    return datetime.now(MARKET_TIMEZONE).date()


def eligible_closes(prices, as_of):
    latest = {}
    for price in prices:
        day = price["price_date"]
        previous = latest.get(price["ticker"])
        if day <= as_of and (previous is None or previous["price_date"] < day):
            latest[price["ticker"]] = price
    return latest
