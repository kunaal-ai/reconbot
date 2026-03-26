"""CSV handoff for Tableau / BI (Milestone 9)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from reconbot.db.repository import ReconRepository


def export_run_handoff(
    repo: ReconRepository,
    run_id: int,
    exports_dir: Path,
) -> tuple[Path, Path]:
    """Write one-row summary + all breaks as CSV. Returns (summary_path, breaks_path)."""

    run = repo.get_run(run_id)
    if run is None:
        raise ValueError(f"run_id {run_id} not found")

    exports_dir.mkdir(parents=True, exist_ok=True)
    summary_path = exports_dir / f"run_{run_id}_summary.csv"
    breaks_path = exports_dir / f"run_{run_id}_breaks.csv"

    by_type = repo.get_breaks_by_type_counts(run_id)
    summary_row = {**asdict(run), "breaks_by_type_json": json.dumps(by_type, sort_keys=True)}
    pd.DataFrame([summary_row]).to_csv(summary_path, index=False)

    breaks = repo.fetch_breaks_all(run_id)
    pd.DataFrame(breaks).to_csv(breaks_path, index=False)

    return summary_path, breaks_path
