"""Two-book trade reconciliation: match status, breaks, severity, summary (Milestone 3)."""

from __future__ import annotations

from datetime import date
from typing import Any, Final

import numpy as np
import pandas as pd

# Total trade count = distinct trade_id across both books (documented policy).
PRICE_TOLERANCE_DEFAULT: Final[float] = 0.01


def _empty_summary(quarantine_count: int) -> dict[str, Any]:
    return {
        "total_trades": 0,
        "matched": 0,
        "match_rate_pct": 0.0,
        "total_breaks": 0,
        "breaks_by_type": {},
        "critical_breaks": 0,
        "high_breaks": 0,
        "total_break_notional_usd": 0.0,
        "quarantine_count": quarantine_count,
    }

BREAK_MATCHED = "MATCHED"
BREAK_PRICE = "BREAK_PRICE"
BREAK_QUANTITY = "BREAK_QUANTITY"
BREAK_OTHER = "BREAK_OTHER"
MISSING_INTERNAL = "MISSING_INTERNAL"
MISSING_EXTERNAL = "MISSING_EXTERNAL"
DUPLICATE = "DUPLICATE"


def _to_date(val: Any) -> date | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    if isinstance(val, date) and not isinstance(val, pd.Timestamp):
        return val
    ts = pd.Timestamp(val)
    if pd.isna(ts):
        return None
    return ts.date()


def score_severity(
    *,
    quantity: float,
    price: float,
    settlement_date: date,
    as_of: date,
) -> int:
    notional = float(quantity) * float(price)
    days_to_settlement = (settlement_date - as_of).days
    if notional > 10_000_000 and days_to_settlement <= 1:
        return 5
    if notional > 1_000_000 or days_to_settlement <= 1:
        return 4
    if notional > 100_000:
        return 3
    if notional > 10_000:
        return 2
    return 1


def _duplicate_trade_ids(df: pd.DataFrame) -> set[str]:
    if df.empty or "trade_id" not in df.columns:
        return set()
    vc = df["trade_id"].astype(str).value_counts()
    return set(vc[vc > 1].index.astype(str))


def _pick_settlement_for_severity(merged_row: pd.Series) -> date:
    for key in ("settlement_date_i", "settlement_date_e"):
        if key in merged_row.index and not pd.isna(merged_row.get(key)):
            d = _to_date(merged_row.get(key))
            if d is not None:
                return d
    raise ValueError("Cannot determine settlement_date for severity")


def _notional_inputs(
    q_i: float | None, p_i: float | None, q_e: float | None, p_e: float | None
) -> tuple[float, float]:
    if q_i is not None and p_i is not None and not (pd.isna(q_i) or pd.isna(p_i)):
        return float(q_i), float(p_i)
    if q_e is not None and p_e is not None:
        return float(q_e), float(p_e)
    if q_i is not None and p_i is not None:
        return float(q_i), float(p_i)
    return 1.0, 1.0


def reconcile(
    internal: pd.DataFrame,
    external: pd.DataFrame,
    *,
    as_of: date,
    price_tolerance: float = PRICE_TOLERANCE_DEFAULT,
    quarantine_count: int = 0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return ``(results, summary)``.

    ``results`` has one row per outcome (including ``MATCHED``). ``summary`` matches
    the pipeline contract; ``total_trades`` is the count of distinct ``trade_id``
    appearing in either input frame.
    """

    if internal.empty and external.empty:
        return pd.DataFrame(), _empty_summary(quarantine_count)

    if internal.empty:
        internal = pd.DataFrame(columns=external.columns)
    if external.empty:
        external = pd.DataFrame(columns=internal.columns)

    dup_i = _duplicate_trade_ids(internal)
    dup_e = _duplicate_trade_ids(external)
    dup_all = dup_i | dup_e

    int_merge = internal[~internal["trade_id"].astype(str).isin(dup_all)].copy()
    ext_merge = external[~external["trade_id"].astype(str).isin(dup_all)].copy()

    merged = pd.merge(
        int_merge,
        ext_merge,
        on="trade_id",
        how="outer",
        suffixes=("_i", "_e"),
        indicator=True,
    )

    records: list[dict[str, Any]] = []

    # Duplicate keys (either book): one DUPLICATE outcome per physical line on each side.
    for _, row in internal[internal["trade_id"].astype(str).isin(dup_all)].iterrows():
        tid = str(row["trade_id"])
        sd = _to_date(row["settlement_date"])
        if sd is None:
            sd = as_of
        q, p = float(row["quantity"]), float(row["price"])
        records.append(
            {
                "trade_id": tid,
                "break_type": DUPLICATE,
                "severity": score_severity(
                    quantity=q, price=p, settlement_date=sd, as_of=as_of
                ),
                "internal_price": float(row["price"]),
                "external_price": np.nan,
                "price_delta": np.nan,
                "internal_qty": int(row["quantity"]),
                "external_qty": np.nan,
                "qty_delta": np.nan,
                "notional_usd": q * p,
                "counterparty": str(row["counterparty"]),
                "settlement_date": str(row["settlement_date"]),
                "isin": str(row["isin"]),
                "asset_class": str(row["asset_class"]),
                "status": str(row["status"]),
            }
        )
    for _, row in external[external["trade_id"].astype(str).isin(dup_all)].iterrows():
        tid = str(row["trade_id"])
        sd = _to_date(row["settlement_date"])
        if sd is None:
            sd = as_of
        q, p = float(row["quantity"]), float(row["price"])
        records.append(
            {
                "trade_id": tid,
                "break_type": DUPLICATE,
                "severity": score_severity(
                    quantity=q, price=p, settlement_date=sd, as_of=as_of
                ),
                "internal_price": np.nan,
                "external_price": float(row["price"]),
                "price_delta": np.nan,
                "internal_qty": np.nan,
                "external_qty": int(row["quantity"]),
                "qty_delta": np.nan,
                "notional_usd": q * p,
                "counterparty": str(row["counterparty"]),
                "settlement_date": str(row["settlement_date"]),
                "isin": str(row["isin"]),
                "asset_class": str(row["asset_class"]),
                "status": str(row["status"]),
            }
        )

    for _, mrow in merged.iterrows():
        tid = str(mrow["trade_id"])
        side = mrow["_merge"]

        if side == "left_only":
            sd = _to_date(mrow.get("settlement_date_i"))
            if sd is None:
                sd = as_of
            q, p = float(mrow["quantity_i"]), float(mrow["price_i"])
            records.append(
                {
                    "trade_id": tid,
                    "break_type": MISSING_EXTERNAL,
                    "severity": score_severity(
                        quantity=q, price=p, settlement_date=sd, as_of=as_of
                    ),
                    "internal_price": float(mrow["price_i"]),
                    "external_price": np.nan,
                    "price_delta": np.nan,
                    "internal_qty": int(mrow["quantity_i"]),
                    "external_qty": np.nan,
                    "qty_delta": np.nan,
                    "notional_usd": q * p,
                    "counterparty": str(mrow["counterparty_i"]),
                    "settlement_date": str(mrow["settlement_date_i"]),
                    "isin": str(mrow["isin_i"]),
                    "asset_class": str(mrow["asset_class_i"]),
                    "status": str(mrow["status_i"]),
                }
            )
            continue

        if side == "right_only":
            sd = _to_date(mrow.get("settlement_date_e"))
            if sd is None:
                sd = as_of
            q, p = float(mrow["quantity_e"]), float(mrow["price_e"])
            records.append(
                {
                    "trade_id": tid,
                    "break_type": MISSING_INTERNAL,
                    "severity": score_severity(
                        quantity=q, price=p, settlement_date=sd, as_of=as_of
                    ),
                    "internal_price": np.nan,
                    "external_price": float(mrow["price_e"]),
                    "price_delta": np.nan,
                    "internal_qty": np.nan,
                    "external_qty": int(mrow["quantity_e"]),
                    "qty_delta": np.nan,
                    "notional_usd": q * p,
                    "counterparty": str(mrow["counterparty_e"]),
                    "settlement_date": str(mrow["settlement_date_e"]),
                    "isin": str(mrow["isin_e"]),
                    "asset_class": str(mrow["asset_class_e"]),
                    "status": str(mrow["status_e"]),
                }
            )
            continue

        # both
        qi, pi = int(mrow["quantity_i"]), float(mrow["price_i"])
        qe, pe = int(mrow["quantity_e"]), float(mrow["price_e"])
        sd = _pick_settlement_for_severity(mrow)
        qn, pn = _notional_inputs(qi, pi, qe, pe)

        price_ok = abs(pi - pe) <= price_tolerance + 1e-9
        qty_ok = qi == qe
        cur_ok = str(mrow["currency_i"]) == str(mrow["currency_e"])
        cp_ok = str(mrow["counterparty_i"]) == str(mrow["counterparty_e"])
        sd_ok = str(mrow["settlement_date_i"]) == str(mrow["settlement_date_e"])

        if price_ok and qty_ok and cur_ok and cp_ok and sd_ok:
            records.append(
                {
                    "trade_id": tid,
                    "break_type": BREAK_MATCHED,
                    "severity": 0,
                    "internal_price": pi,
                    "external_price": pe,
                    "price_delta": pe - pi,
                    "internal_qty": qi,
                    "external_qty": qe,
                    "qty_delta": qe - qi,
                    "notional_usd": float(qi) * pi,
                    "counterparty": str(mrow["counterparty_i"]),
                    "settlement_date": str(mrow["settlement_date_i"]),
                    "isin": str(mrow["isin_i"]),
                    "asset_class": str(mrow["asset_class_i"]),
                    "status": str(mrow["status_i"]),
                }
            )
            continue

        if not price_ok:
            bt = BREAK_PRICE
        elif not qty_ok:
            bt = BREAK_QUANTITY
        else:
            bt = BREAK_OTHER

        records.append(
            {
                "trade_id": tid,
                "break_type": bt,
                "severity": score_severity(
                    quantity=qn, price=pn, settlement_date=sd, as_of=as_of
                ),
                "internal_price": pi,
                "external_price": pe,
                "price_delta": pe - pi,
                "internal_qty": qi,
                "external_qty": qe,
                "qty_delta": qe - qi,
                "notional_usd": qn * pn,
                "counterparty": str(mrow["counterparty_i"]),
                "settlement_date": str(mrow["settlement_date_i"]),
                "isin": str(mrow["isin_i"]),
                "asset_class": str(mrow["asset_class_i"]),
                "status": str(mrow["status_i"]),
            }
        )

    result_df = pd.DataFrame.from_records(records)
    uid = pd.Index(
        pd.unique(
            pd.concat(
                [internal["trade_id"].astype(str), external["trade_id"].astype(str)],
                ignore_index=True,
            )
        )
    )
    total_trades = int(len(uid))

    matched = int((result_df["break_type"] == BREAK_MATCHED).sum()) if not result_df.empty else 0
    breaks_df = result_df[result_df["break_type"] != BREAK_MATCHED] if not result_df.empty else result_df
    total_breaks = int(len(breaks_df))

    match_rate_pct = (matched / total_trades * 100.0) if total_trades else 0.0

    breaks_by_type: dict[str, int] = {}
    if not breaks_df.empty:
        breaks_by_type = breaks_df["break_type"].value_counts().to_dict()

    critical_breaks = int((breaks_df["severity"] == 5).sum()) if not breaks_df.empty else 0
    high_breaks = int((breaks_df["severity"] == 4).sum()) if not breaks_df.empty else 0
    total_break_notional_usd = (
        float(breaks_df["notional_usd"].sum()) if not breaks_df.empty else 0.0
    )

    summary: dict[str, Any] = {
        "total_trades": total_trades,
        "matched": matched,
        "match_rate_pct": round(match_rate_pct, 4),
        "total_breaks": total_breaks,
        "breaks_by_type": breaks_by_type,
        "critical_breaks": critical_breaks,
        "high_breaks": high_breaks,
        "total_break_notional_usd": total_break_notional_usd,
        "quarantine_count": quarantine_count,
    }

    return result_df, summary
