"""Explicit CSV contracts for four independent broker feeds."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Adapter:
    name: str
    fields: dict[str, str]
    date_format: str
    delimiter: str
    decimal: str
    grouping: str
    sides: dict[str, str]


# Keys are canonical. Values are the source headers after punctuation normalization.
ADAPTERS = {
    "cedar": Adapter("Cedar Direct", {
        "external_id": "trade_id", "owner": "account_holder", "ticker": "symbol",
        "company": "issuer", "sector": "industry", "transaction_type": "side",
        "quantity": "shares", "unit_price": "trade_price", "currency": "ccy",
        "transaction_date": "trade_date",
    }, "%Y-%m-%d", ",", ".", ",", {"B": "BUY", "S": "SELL"}),
    "harbor": Adapter("Harbor Securities", {
        "external_id": "execution_ref", "owner": "client", "ticker": "instrument",
        "company": "security_name", "sector": "sector_group", "transaction_type": "action",
        "quantity": "units_filled", "unit_price": "execution_rate", "currency": "settle_currency",
        "transaction_date": "execution_day",
    }, "%d/%m/%Y", ";", ",", ".", {"PURCHASE": "BUY", "DISPOSAL": "SELL"}),
    "meridian": Adapter("Meridian Investments", {
        "external_id": "deal_number", "owner": "portfolio", "ticker": "scrip_code",
        "company": "scrip_description", "sector": "market_bucket", "transaction_type": "direction",
        "quantity": "filled_qty", "unit_price": "net_rate", "currency": "denomination",
        "transaction_date": "booked_on",
    }, "%d-%b-%Y", ",", ".", " ", {"LONG": "BUY", "EXIT": "SELL"}),
    "quartz": Adapter("Quartz Wealth", {
        "external_id": "order_line", "owner": "beneficiary", "ticker": "asset",
        "company": "listed_entity", "sector": "classification", "transaction_type": "movement",
        "quantity": "lots", "unit_price": "price_paise", "currency": "iso",
        "transaction_date": "value_dt",
    }, "%Y%m%d", "|", ".", "_", {"IN": "BUY", "OUT": "SELL"}),
}

PRICE_FIELDS = ("ticker", "price_date", "close_price", "currency")
OPTIONAL_FIELDS = {"external_id"}
