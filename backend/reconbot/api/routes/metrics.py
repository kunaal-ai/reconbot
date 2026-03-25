"""Aggregated metrics for dashboards."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from reconbot.api.deps import inject_repository
from reconbot.api.schemas import CounterpartyBreak, TrendPoint
from reconbot.db.repository import ReconRepository

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/trend", response_model=list[TrendPoint])
def match_rate_trend(
    days: int = Query(7, ge=1, le=365),
    repo: ReconRepository = Depends(inject_repository),
) -> list[TrendPoint]:
    rows = repo.get_break_trend(days=days)
    return [TrendPoint.model_validate(r) for r in rows]


@router.get("/counterparties", response_model=list[CounterpartyBreak])
def top_counterparty_breaks(
    run_id: int = Query(..., ge=1),
    limit: int = Query(5, ge=1, le=50),
    repo: ReconRepository = Depends(inject_repository),
) -> list[CounterpartyBreak]:
    if repo.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found")
    rows = repo.get_top_counterparties(run_id, limit=limit)
    return [CounterpartyBreak.model_validate(r) for r in rows]
