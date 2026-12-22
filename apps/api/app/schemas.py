from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from src.validation import RowError, normalize_ticker

from .market import market_today

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Color = Literal["sage", "lavender", "peach", "blue", "butter"]
Icon = Literal["wallet", "chart", "users", "briefcase"]
PositivePrice = Annotated[Decimal, Field(gt=0, le=1_000_000_000, max_digits=20, decimal_places=8)]


def historical_date(day):
    if not date(1900, 1, 1) <= day <= market_today():
        raise ValueError("Date must be between 1900 and today.")
    return day


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PortfolioInput(Strict):
    name: Name
    color: Color = "sage"
    icon: Icon = "wallet"


class PortfolioEdit(PortfolioInput):
    archived: bool = False


class ProfileInput(Strict):
    display_name: Name
    purpose: Literal["personal", "family", "multiple"] = "personal"
    currency: Literal["INR"] = "INR"
    market: Literal["India"] = "India"


class OnboardingInput(ProfileInput):
    portfolio: PortfolioInput


class TradeFields(Strict):
    owner: Label
    source: Name = "Manual"
    ticker: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    company: Label
    sector: Label
    transaction_type: Literal["BUY", "SELL"]
    quantity: Annotated[Decimal, Field(gt=0, le=1_000_000_000, max_digits=18, decimal_places=6)]
    unit_price: PositivePrice
    fees: Annotated[Decimal, Field(ge=0, le=1_000_000_000, max_digits=20, decimal_places=8)] = Decimal(0)
    currency: Literal["INR"] = "INR"
    transaction_date: date

    @field_validator("ticker")
    @classmethod
    def ticker_format(cls, value):
        try:
            return normalize_ticker(value)
        except RowError as error:
            raise ValueError(str(error)) from error

    @field_validator("transaction_date")
    @classmethod
    def date_format(cls, value):
        return historical_date(value)

    @model_validator(mode="after")
    def sell_fees(self):
        if self.transaction_type == "SELL" and self.fees > self.quantity * self.unit_price:
            raise ValueError("Sale fees cannot exceed gross proceeds.")
        return self


class TradeInput(TradeFields):
    portfolio_id: UUID


class PriceInput(Strict):
    ticker: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    price_date: date
    close_price: PositivePrice
    currency: Literal["INR"] = "INR"

    @field_validator("ticker")
    @classmethod
    def ticker_format(cls, value):
        return TradeFields.ticker_format(value)

    @field_validator("price_date")
    @classmethod
    def date_format(cls, value):
        return historical_date(value)


class SnapshotInput(Strict):
    portfolio_id: UUID | None = None
    as_of: date

    @field_validator("as_of")
    @classmethod
    def date_format(cls, value):
        return historical_date(value)


class DeletionInput(Strict):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    confirmation: Literal["DELETE"]
