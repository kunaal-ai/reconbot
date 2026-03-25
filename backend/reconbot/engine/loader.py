"""Load trade CSVs with validation and quarantine bad rows (Milestone 2).

Uses fast pandas reads + vectorized checks, then re-validates clean rows with
:class:`TradeRow` so rules stay aligned with Pydantic validators.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from pydantic import TypeAdapter, ValidationError

from reconbot.datagen import CSV_COLUMNS
from reconbot.engine.models import (
    ALLOWED_ASSET,
    ALLOWED_CURRENCIES,
    ALLOWED_STATUS,
    ISIN_PATTERN,
    TradeRow,
)

READ_DTYPES: Final[dict[str, str]] = {
    "trade_id": "string",
    "isin": "string",
    "asset_class": "string",
    "currency": "string",
    "counterparty": "string",
    "trade_date": "string",
    "settlement_date": "string",
    "status": "string",
}

_TRADE_LIST_ADAPTER = TypeAdapter(list[TradeRow])


def _empty_or_na(s: pd.Series) -> pd.Series:
    return s.isna() | (s.astype("string").str.strip() == "")


def _read_trades_csv(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"CSV not found: {path}")
    return pd.read_csv(
        path,
        dtype=READ_DTYPES,
        engine="c",
    )


def _validate_frame(
    df: pd.DataFrame,
    *,
    source: str,
    as_of: date,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ``(quarantine_df, clean_df)`` with ``failure_reason`` on quarantine rows."""

    missing_cols = [c for c in CSV_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing columns: {missing_cols}")

    for col in CSV_COLUMNS:
        if col not in ("quantity", "price"):
            df[col] = df[col].astype("string")

    trade_id = df["trade_id"].astype("string")
    isin = df["isin"].astype("string")
    asset_class = df["asset_class"].astype("string")
    currency = df["currency"].astype("string")
    counterparty = df["counterparty"].astype("string")
    trade_date_raw = df["trade_date"].astype("string")
    settlement_raw = df["settlement_date"].astype("string")
    status = df["status"].astype("string")

    qty_num = pd.to_numeric(df["quantity"], errors="coerce")
    price_num = pd.to_numeric(df["price"], errors="coerce")

    trade_dt = pd.to_datetime(trade_date_raw, errors="coerce")
    settle_dt = pd.to_datetime(settlement_raw, errors="coerce")

    as_of_ts = pd.Timestamp(as_of)
    if as_of_ts.tzinfo is not None:
        as_of_ts = as_of_ts.tz_localize(None)
    as_of_ts = as_of_ts.normalize()

    dup_mask = df.duplicated(subset=["trade_id"], keep=False)

    missing_critical = (
        _empty_or_na(trade_id)
        | _empty_or_na(isin)
        | qty_num.isna()
        | price_num.isna()
        | _empty_or_na(asset_class)
        | _empty_or_na(currency)
        | _empty_or_na(counterparty)
        | _empty_or_na(trade_date_raw)
        | _empty_or_na(settlement_raw)
        | _empty_or_na(status)
    )

    bad_tid = ~(trade_id.str.match(r"^TRD-", na=False))
    bad_isin = ~isin.str.fullmatch(ISIN_PATTERN.pattern, na=False)
    bad_asset = ~asset_class.isin(ALLOWED_ASSET)
    bad_currency = ~currency.isin(ALLOWED_CURRENCIES)
    bad_counterparty = _empty_or_na(counterparty)
    bad_status = ~status.isin(ALLOWED_STATUS)

    qty_not_int = qty_num.notna() & (np.floor(qty_num) != qty_num)
    qty_non_positive = qty_num.notna() & (qty_num <= 0)

    price_non_positive = price_num.notna() & (price_num <= 0)
    price_bad_decimals = pd.Series(False, index=df.index)
    ok_price = price_num.notna() & (price_num > 0)
    if ok_price.any():
        rounded = np.round(price_num[ok_price], 2)
        price_bad_decimals.loc[ok_price] = (price_num[ok_price] - rounded).abs() > 1e-6

    bad_trade_parse = trade_dt.isna()
    bad_settle_parse = settle_dt.isna()
    trade_future = trade_dt.notna() & (trade_dt.dt.normalize() > as_of_ts)
    settle_before_trade = trade_dt.notna() & settle_dt.notna() & (
        settle_dt.dt.normalize() < trade_dt.dt.normalize()
    )

    reason = np.select(
        [
            missing_critical.to_numpy(),
            dup_mask.to_numpy(),
            bad_tid.to_numpy(),
            bad_isin.to_numpy(),
            bad_asset.to_numpy(),
            qty_not_int.to_numpy() | qty_non_positive.to_numpy(),
            price_non_positive.to_numpy() | price_bad_decimals.to_numpy(),
            bad_currency.to_numpy(),
            bad_counterparty.to_numpy(),
            bad_status.to_numpy(),
            bad_trade_parse.to_numpy(),
            trade_future.to_numpy(),
            bad_settle_parse.to_numpy(),
            settle_before_trade.to_numpy(),
        ],
        [
            "missing_or_empty_required_field",
            "duplicate_trade_id_in_file",
            "invalid_trade_id_prefix",
            "invalid_isin",
            "invalid_asset_class",
            "invalid_quantity",
            "invalid_price",
            "invalid_currency",
            "invalid_counterparty",
            "invalid_status",
            "invalid_trade_date",
            "trade_date_in_future",
            "invalid_settlement_date",
            "settlement_before_trade_date",
        ],
        default=None,
    )

    reason_ser = pd.Series(list(reason), index=df.index, dtype=object)
    is_bad = reason_ser.notna()

    q_rows = df.loc[is_bad].copy()
    q_rows.insert(0, "source", source)
    q_rows["failure_reason"] = reason_ser.loc[q_rows.index].astype("string")

    clean = df.loc[~is_bad].copy()

    if not clean.empty:
        records: list[dict[str, Any]] = []
        for orig_idx in clean.index:
            records.append(
                {
                    "trade_id": str(df.at[orig_idx, "trade_id"]),
                    "isin": str(df.at[orig_idx, "isin"]),
                    "asset_class": str(df.at[orig_idx, "asset_class"]),
                    "quantity": int(df.at[orig_idx, "quantity"]),
                    "price": float(df.at[orig_idx, "price"]),
                    "currency": str(df.at[orig_idx, "currency"]),
                    "counterparty": str(df.at[orig_idx, "counterparty"]),
                    "trade_date": trade_dt.loc[orig_idx].date(),
                    "settlement_date": settle_dt.loc[orig_idx].date(),
                    "status": str(df.at[orig_idx, "status"]),
                }
            )
        try:
            _TRADE_LIST_ADAPTER.validate_python(records)
        except ValidationError as e:
            raise AssertionError(
                "Vectorized clean rows disagreed with TradeRow model; fix loader checks."
            ) from e

    clean = clean.reset_index(drop=True)
    q_rows = q_rows.reset_index(drop=True)
    return q_rows, clean


@dataclass(frozen=True, slots=True)
class LoadResult:
    internal: pd.DataFrame
    external: pd.DataFrame
    quarantine_path: Path | None
    quarantine_rows: int


def load_trades_pair(
    internal_path: Path,
    external_path: Path,
    *,
    quarantine_dir: Path,
    as_of: date | None = None,
    quarantine_basename: str | None = None,
) -> LoadResult:
    """Load internal + external CSVs, write one combined quarantine file if needed.

    ``as_of`` defaults to today's UTC date for *trade_date not in future*.
    """

    as_of_d = as_of or datetime.now(timezone.utc).date()

    q_dir = Path(quarantine_dir)
    q_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    name = quarantine_basename or f"quarantine_{stamp}.csv"
    q_path = q_dir / name

    df_i = _read_trades_csv(internal_path)
    df_e = _read_trades_csv(external_path)

    q_i, clean_i = _validate_frame(df_i, source="internal", as_of=as_of_d)
    q_e, clean_e = _validate_frame(df_e, source="external", as_of=as_of_d)

    parts = [p for p in (q_i, q_e) if not p.empty]
    if parts:
        combined = pd.concat(parts, ignore_index=True)
        combined.to_csv(q_path, index=False)
        quarantine_path: Path | None = q_path
        n_q = len(combined)
    else:
        quarantine_path = None
        n_q = 0

    return LoadResult(
        internal=clean_i,
        external=clean_e,
        quarantine_path=quarantine_path,
        quarantine_rows=n_q,
    )
