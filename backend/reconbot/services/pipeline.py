"""Orchestrates load → reconcile → persist (Milestone 5)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from reconbot.db.repository import ReconRepository
from reconbot.engine.loader import load_trades_pair
from reconbot.engine.reconciler import PRICE_TOLERANCE_DEFAULT, reconcile
from reconbot.services.handoff import export_run_handoff

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PipelineResult:
    run_id: int
    summary: dict[str, Any]
    duration_seconds: float
    quarantine_rows: int
    quarantine_path: Path | None
    internal_rows_loaded: int
    external_rows_loaded: int
    results: pd.DataFrame
    handoff_summary_csv: Path | None = None
    handoff_breaks_csv: Path | None = None


def run_pipeline(
    *,
    internal_path: Path,
    external_path: Path,
    quarantine_dir: Path,
    database_path: Path,
    as_of: date | None = None,
    price_tolerance: float = PRICE_TOLERANCE_DEFAULT,
    quarantine_basename: str | None = None,
    exports_dir: Path | None = None,
) -> PipelineResult:
    """Load both CSVs, reconcile clean rows, write ``run_log`` + ``breaks``.

    Raises ``FileNotFoundError`` if input CSVs are missing.
    """

    t0 = time.perf_counter()
    as_of_d = as_of or datetime.now(timezone.utc).date()

    logger.info(
        "pipeline start as_of=%s internal=%s external=%s",
        as_of_d,
        internal_path,
        external_path,
    )

    loaded = load_trades_pair(
        internal_path,
        external_path,
        quarantine_dir=quarantine_dir,
        as_of=as_of_d,
        quarantine_basename=quarantine_basename,
    )
    logger.info(
        "pipeline loaded internal_rows=%s external_rows=%s quarantine=%s",
        len(loaded.internal),
        len(loaded.external),
        loaded.quarantine_rows,
    )

    results, summary = reconcile(
        loaded.internal,
        loaded.external,
        as_of=as_of_d,
        price_tolerance=price_tolerance,
        quarantine_count=loaded.quarantine_rows,
    )
    logger.info(
        "pipeline reconciled total_trades=%s matched=%s breaks=%s",
        summary["total_trades"],
        summary["matched"],
        summary["total_breaks"],
    )

    repo = ReconRepository(database_path)
    repo.ensure_schema()
    pre_persist = time.perf_counter() - t0
    run_id = repo.insert_run(
        summary=summary,
        duration_seconds=pre_persist,
        run_date=as_of_d,
        internal_rows_loaded=len(loaded.internal),
        external_rows_loaded=len(loaded.external),
    )
    repo.save_breaks(run_id, results)
    duration = time.perf_counter() - t0
    repo.set_duration_seconds(run_id, duration)

    handoff_summary: Path | None = None
    handoff_breaks: Path | None = None
    if exports_dir is not None:
        handoff_summary, handoff_breaks = export_run_handoff(repo, run_id, exports_dir)

    logger.info("pipeline done run_id=%s duration_s=%.3f", run_id, duration)

    return PipelineResult(
        run_id=run_id,
        summary=summary,
        duration_seconds=duration,
        quarantine_rows=loaded.quarantine_rows,
        quarantine_path=loaded.quarantine_path,
        internal_rows_loaded=len(loaded.internal),
        external_rows_loaded=len(loaded.external),
        results=results,
        handoff_summary_csv=handoff_summary,
        handoff_breaks_csv=handoff_breaks,
    )
