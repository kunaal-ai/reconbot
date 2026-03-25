"""Pydantic models for validated trade rows (Milestone 2)."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final

from pydantic import BaseModel, Field, field_validator, model_validator

from reconbot.datagen import ASSET_CLASSES, CURRENCIES, STATUSES

ALLOWED_CURRENCIES: Final[frozenset[str]] = frozenset(CURRENCIES)
ALLOWED_ASSET: Final[frozenset[str]] = frozenset(ASSET_CLASSES)
ALLOWED_STATUS: Final[frozenset[str]] = frozenset(STATUSES)
ISIN_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


class TradeRow(BaseModel):
    """One trade row after successful validation."""

    model_config = {"str_strip_whitespace": True, "extra": "forbid"}

    trade_id: str = Field(min_length=1)
    isin: str = Field(min_length=12, max_length=12)
    asset_class: str
    quantity: int = Field(gt=0)
    price: float = Field(gt=0)
    currency: str
    counterparty: str = Field(min_length=1)
    trade_date: date
    settlement_date: date
    status: str

    @field_validator("trade_id")
    @classmethod
    def trade_id_prefix(cls, v: str) -> str:
        if not v.startswith("TRD-"):
            raise ValueError("trade_id must start with TRD-")
        return v

    @field_validator("isin")
    @classmethod
    def isin_format(cls, v: str) -> str:
        if not ISIN_PATTERN.fullmatch(v):
            raise ValueError("isin must match [A-Z]{2}[A-Z0-9]{9}[0-9]")
        return v

    @field_validator("asset_class")
    @classmethod
    def asset_allowed(cls, v: str) -> str:
        if v not in ALLOWED_ASSET:
            raise ValueError(f"asset_class must be one of {sorted(ALLOWED_ASSET)}")
        return v

    @field_validator("currency")
    @classmethod
    def currency_allowed(cls, v: str) -> str:
        if v not in ALLOWED_CURRENCIES:
            raise ValueError(f"currency must be one of {sorted(ALLOWED_CURRENCIES)}")
        return v

    @field_validator("status")
    @classmethod
    def status_allowed(cls, v: str) -> str:
        if v not in ALLOWED_STATUS:
            raise ValueError(f"status must be one of {sorted(ALLOWED_STATUS)}")
        return v

    @field_validator("price")
    @classmethod
    def price_max_two_decimals(cls, v: float) -> float:
        try:
            d = Decimal(str(v))
        except (InvalidOperation, ValueError) as e:
            raise ValueError("price must be a valid number") from e
        exp = d.as_tuple().exponent
        if isinstance(exp, int) and exp < -2:
            raise ValueError("price may have at most 2 decimal places")
        if d <= 0:
            raise ValueError("price must be > 0")
        return float(d)

    @field_validator("quantity")
    @classmethod
    def quantity_int(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("quantity must be > 0")
        return v

    @model_validator(mode="after")
    def settlement_on_or_after_trade(self) -> TradeRow:
        if self.settlement_date < self.trade_date:
            raise ValueError("settlement_date must be >= trade_date")
        return self
