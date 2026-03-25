"""Synthetic trade CSV generator for reconciliation tests and demos (Milestone 1).

Builds a canonical internal book and a mutated external book with a configurable
fraction of rows selected for breaks. Each break row is assigned exactly one
primary anomaly type (price, quantity, missing internal, missing external, duplicate).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from faker import Faker
from pandas.tseries.offsets import BDay

BANKS = [
    "GOLDMAN_SACHS",
    "JP_MORGAN",
    "BARCLAYS",
    "DEUTSCHE_BANK",
    "UBS",
    "CREDIT_SUISSE",
    "CITI",
    "MORGAN_STANLEY",
    "HSBC",
    "BNP_PARIBAS",
]

CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF"]
ASSET_CLASSES = ["EQUITY", "BOND", "FX", "DERIVATIVE"]
STATUSES = ["PENDING", "SETTLED", "FAILED"]

CSV_COLUMNS = [
    "trade_id",
    "isin",
    "asset_class",
    "quantity",
    "price",
    "currency",
    "counterparty",
    "trade_date",
    "settlement_date",
    "status",
]


@dataclass(frozen=True, slots=True)
class GenerationBreakdown:
    """How many trade_ids were selected per anomaly bucket (disjoint)."""

    price: int
    quantity: int
    missing_internal: int
    missing_external: int
    duplicate: int


def _isin_strings(n: int, rng: np.random.Generator) -> np.ndarray:
    letters = np.array(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), dtype="<U1")
    alnum = np.array(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"), dtype="<U1")
    digits = np.array(list("0123456789"), dtype="<U1")

    c0 = letters[rng.integers(0, 26, size=n)]
    c1 = letters[rng.integers(0, 26, size=n)]
    mid_idx = rng.integers(0, 36, size=(n, 9))
    mid_rows = alnum[mid_idx]
    last = digits[rng.integers(0, 10, size=n)]

    out = np.empty(n, dtype=object)
    for i in range(n):
        out[i] = f"{c0[i]}{c1[i]}{''.join(mid_rows[i].tolist())}{last[i]}"
    return out


def _build_base_frame(
    total_trades: int,
    rng: np.random.Generator,
    *,
    as_of: pd.Timestamp,
) -> pd.DataFrame:
    trade_ids = np.array([f"TRD-{i + 1:010d}" for i in range(total_trades)], dtype=object)
    isins = _isin_strings(total_trades, rng)
    quantities = rng.integers(100, 100_001, size=total_trades)
    prices = np.round(rng.uniform(1.0, 5000.0, size=total_trades), 2)
    currencies = rng.choice(np.array(CURRENCIES, dtype=object), size=total_trades)
    asset_classes = rng.choice(np.array(ASSET_CLASSES, dtype=object), size=total_trades)
    counterparties = rng.choice(np.array(BANKS, dtype=object), size=total_trades)

    bdays = pd.bdate_range(end=as_of.normalize(), periods=90, freq="B")
    trade_dates = rng.choice(bdays.to_numpy(dtype="datetime64[ns]"), size=total_trades)
    td_series = pd.Series(pd.to_datetime(trade_dates))
    settlement_dates = td_series + BDay(2)

    status_weights = np.array([0.72, 0.23, 0.05], dtype=float)
    statuses = rng.choice(np.array(STATUSES, dtype=object), size=total_trades, p=status_weights)

    return pd.DataFrame(
        {
            "trade_id": trade_ids,
            "isin": isins,
            "asset_class": asset_classes,
            "quantity": quantities.astype(np.int64),
            "price": prices.astype(float),
            "currency": currencies,
            "counterparty": counterparties,
            "trade_date": td_series.dt.strftime("%Y-%m-%d"),
            "settlement_date": settlement_dates.dt.strftime("%Y-%m-%d"),
            "status": statuses,
        },
        columns=CSV_COLUMNS,
    )


def _counts_for_error_pool(n_err: int) -> GenerationBreakdown:
    if n_err <= 0:
        return GenerationBreakdown(0, 0, 0, 0, 0)
    n_price = (n_err * 40) // 100
    n_qty = (n_err * 25) // 100
    n_mi = (n_err * 20) // 100
    n_me = (n_err * 10) // 100
    n_dup = n_err - n_price - n_qty - n_mi - n_me
    return GenerationBreakdown(
        price=n_price,
        quantity=n_qty,
        missing_internal=n_mi,
        missing_external=n_me,
        duplicate=n_dup,
    )


def _split_ids(
    all_ids: np.ndarray,
    breakdown: GenerationBreakdown,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    shuffled = rng.permutation(all_ids)
    i = 0
    ids_price = shuffled[i : i + breakdown.price]
    i += breakdown.price
    ids_qty = shuffled[i : i + breakdown.quantity]
    i += breakdown.quantity
    ids_mi = shuffled[i : i + breakdown.missing_internal]
    i += breakdown.missing_internal
    ids_me = shuffled[i : i + breakdown.missing_external]
    i += breakdown.missing_external
    ids_dup = shuffled[i : i + breakdown.duplicate]
    return ids_price, ids_qty, ids_mi, ids_me, ids_dup


def _apply_price_breaks(df_ext: pd.DataFrame, ids: np.ndarray, rng: np.random.Generator) -> None:
    for tid in ids:
        mask = df_ext["trade_id"] == tid
        if not bool(mask.any()):
            continue
        idx = df_ext.index[mask][0]
        orig = float(df_ext.at[idx, "price"])
        sign = 1.0 if rng.random() < 0.5 else -1.0
        delta = sign * rng.uniform(0.02, 5.0)
        new_price = round(orig + delta, 2)
        if abs(new_price - orig) <= 0.01:
            new_price = round(orig + 2.0, 2)
        df_ext.at[idx, "price"] = new_price


def _apply_quantity_breaks(df_ext: pd.DataFrame, ids: np.ndarray, rng: np.random.Generator) -> None:
    for tid in ids:
        mask = df_ext["trade_id"] == tid
        if not bool(mask.any()):
            continue
        idx = df_ext.index[mask][0]
        orig = int(df_ext.at[idx, "quantity"])
        delta = int(rng.integers(1, 101))
        sign = 1 if rng.random() < 0.5 else -1
        new_qty = orig + sign * delta
        if new_qty <= 0:
            new_qty = orig + delta
        df_ext.at[idx, "quantity"] = int(new_qty)


def generate_trade_files(
    total_trades: int,
    *,
    error_rate: float = 0.03,
    seed: int | None = None,
    as_of: pd.Timestamp | None = None,
    internal_path: Path | None = None,
    external_path: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Return ``(internal_df, external_df, summary)`` and optionally write CSVs.

    Rows in the two files may differ after ``missing_*`` mutations.
    """

    if total_trades < 1:
        raise ValueError("total_trades must be >= 1")
    if not 0.0 <= error_rate <= 1.0:
        raise ValueError("error_rate must be between 0 and 1")

    rng = np.random.default_rng(seed)
    if seed is not None:
        Faker.seed(seed)

    as_of_ts = pd.Timestamp(as_of) if as_of is not None else pd.Timestamp.utcnow().normalize()

    base = _build_base_frame(total_trades, rng, as_of=as_of_ts)
    internal_df = base.copy()
    external_df = base.copy()

    n_err = max(0, min(total_trades, int(round(total_trades * error_rate))))
    breakdown = _counts_for_error_pool(n_err)
    ids_price, ids_qty, ids_mi, ids_me, ids_dup = _split_ids(
        base["trade_id"].to_numpy(),
        breakdown,
        rng,
    )

    _apply_price_breaks(external_df, ids_price, rng)
    _apply_quantity_breaks(external_df, ids_qty, rng)

    internal_df = internal_df[~internal_df["trade_id"].isin(ids_mi)].reset_index(drop=True)
    external_df = external_df[~external_df["trade_id"].isin(ids_me)].reset_index(drop=True)

    dup_rows = internal_df[internal_df["trade_id"].isin(ids_dup)]
    if not dup_rows.empty:
        internal_df = pd.concat([internal_df, dup_rows], ignore_index=True)

    internal_df["price"] = internal_df["price"].round(2)
    external_df["price"] = external_df["price"].round(2)

    appended_dup_count = int(len(dup_rows))
    summary: dict[str, Any] = {
        "base_trades": total_trades,
        "internal_rows": int(len(internal_df)),
        "external_rows": int(len(external_df)),
        "error_target_rows": n_err,
        "breaks_price": int(len(ids_price)),
        "breaks_quantity": int(len(ids_qty)),
        "missing_internal_rows_removed": int(len(ids_mi)),
        "missing_external_rows_removed": int(len(ids_me)),
        "duplicate_rows_appended": appended_dup_count,
    }

    if internal_path is not None:
        internal_path.parent.mkdir(parents=True, exist_ok=True)
        internal_df.to_csv(internal_path, index=False)
    if external_path is not None:
        external_path.parent.mkdir(parents=True, exist_ok=True)
        external_df.to_csv(external_path, index=False)

    return internal_df, external_df, summary


def format_generation_stdout(summary: dict[str, Any]) -> str:
    """Human-readable one-block message for CLI logging."""

    return (
        f"Generated {summary['base_trades']:,} base trades.\n"
        f"  internal_rows={summary['internal_rows']:,} "
        f"external_rows={summary['external_rows']:,}\n"
        f"  error_pool~{summary['error_target_rows']:,} "
        f"(price={summary['breaks_price']}, qty={summary['breaks_quantity']}, "
        f"missing_internal=-{summary['missing_internal_rows_removed']}, "
        f"missing_external=-{summary['missing_external_rows_removed']}, "
        f"duplicate_rows+= {summary['duplicate_rows_appended']})"
    )
