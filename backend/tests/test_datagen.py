"""Milestone 1: synthetic trade data generator."""

from pathlib import Path

import pandas as pd
import pytest

from reconbot.datagen import CSV_COLUMNS, GenerationBreakdown, _counts_for_error_pool, _split_ids
from reconbot.datagen import generate_trade_files


def test_counts_for_error_pool_rounds_to_total() -> None:
    for n_err in (1, 3, 10, 100, 10_000):
        b = _counts_for_error_pool(n_err)
        assert b.price + b.quantity + b.missing_internal + b.missing_external + b.duplicate == n_err


def test_split_ids_partitions_disjoint() -> None:
    import numpy as np

    rng = np.random.default_rng(7)
    all_ids = np.array([f"T{i}" for i in range(200)])
    b = GenerationBreakdown(40, 25, 20, 10, 5)
    p, q, mi, me, d = _split_ids(all_ids, b, rng)
    joined = {*p, *q, *mi, *me, *d}
    assert len(joined) == 100
    assert len(p) == 40 and len(q) == 25 and len(mi) == 20 and len(me) == 10 and len(d) == 5


def test_generate_makes_csv_roundtrip(tmp_path: Path) -> None:
    internal = tmp_path / "internal_trades.csv"
    external = tmp_path / "external_trades.csv"
    as_of = pd.Timestamp("2025-01-15")
    internal_df, external_df, summary = generate_trade_files(
        5_000,
        error_rate=0.03,
        seed=42,
        as_of=as_of,
        internal_path=internal,
        external_path=external,
    )

    assert internal.exists() and external.exists()
    assert list(internal_df.columns) == CSV_COLUMNS
    assert summary["base_trades"] == 5_000
    assert summary["internal_rows"] != summary["external_rows"] or summary["duplicate_rows_appended"] > 0

    read_i = pd.read_csv(internal)
    read_e = pd.read_csv(external)
    assert len(read_i) == summary["internal_rows"]
    assert len(read_e) == summary["external_rows"]


def test_error_buckets_sum_to_target_rows() -> None:
    summary = generate_trade_files(10_000, error_rate=0.03, seed=2)[2]
    parts = (
        summary["breaks_price"],
        summary["breaks_quantity"],
        summary["missing_internal_rows_removed"],
        summary["missing_external_rows_removed"],
        summary["duplicate_rows_appended"],
    )
    assert sum(parts) == summary["error_target_rows"]


def test_price_and_quantity_mutations_visible() -> None:
    internal, external, summary = generate_trade_files(
        2_000, error_rate=0.2, seed=99, as_of=pd.Timestamp("2024-06-01")
    )
    merged = internal.merge(
        external,
        on="trade_id",
        suffixes=("_i", "_e"),
        how="inner",
    )
    price_diff = (merged["price_i"] - merged["price_e"]).abs() > 0.01
    qty_diff = merged["quantity_i"] != merged["quantity_e"]
    assert price_diff.any() or summary["breaks_price"] == 0
    assert qty_diff.any() or summary["breaks_quantity"] == 0
    assert summary["breaks_price"] > 0
    assert summary["breaks_quantity"] > 0


def test_duplicate_ids_appear_twice_in_internal() -> None:
    internal, _, summary = generate_trade_files(
        1_000, error_rate=0.5, seed=123, as_of=pd.Timestamp("2024-06-01")
    )
    assert summary["duplicate_rows_appended"] > 0
    vc = internal["trade_id"].value_counts()
    assert (vc > 1).any()


def test_reproducible_with_seed(tmp_path: Path) -> None:
    i1, e1 = tmp_path / "i1.csv", tmp_path / "e1.csv"
    i2, e2 = tmp_path / "i2.csv", tmp_path / "e2.csv"
    generate_trade_files(500, seed=7, internal_path=i1, external_path=e1)
    generate_trade_files(500, seed=7, internal_path=i2, external_path=e2)
    assert i1.read_text() == i2.read_text()
    assert e1.read_text() == e2.read_text()


def test_invalid_total_trades() -> None:
    with pytest.raises(ValueError, match="total_trades"):
        generate_trade_files(0)


def test_invalid_error_rate() -> None:
    with pytest.raises(ValueError, match="error_rate"):
        generate_trade_files(100, error_rate=1.5)
