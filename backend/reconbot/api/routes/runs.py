"""Run lifecycle: trigger pipeline, list runs, breaks."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from reconbot.api.deps import inject_repository, inject_settings
from reconbot.api.schemas import (
    BreakRowOut,
    BreaksPageResponse,
    RunCreateRequest,
    RunCreatedResponse,
    RunOut,
    RunSummaryResponse,
    RunsListResponse,
)
from reconbot.config import Settings
from reconbot.db.repository import ReconRepository, RunRow
from reconbot.services.pipeline import run_pipeline

router = APIRouter(prefix="/runs", tags=["runs"])

_MAX_PAGE = 500


def _run_to_out(row: RunRow) -> RunOut:
    return RunOut(
        id=row.id,
        run_date=row.run_date,
        run_timestamp=row.run_timestamp,
        status=row.status,
        error_message=row.error_message,
        total_trades=row.total_trades,
        matched=row.matched,
        match_rate_pct=row.match_rate_pct,
        total_breaks=row.total_breaks,
        critical_breaks=row.critical_breaks,
        high_breaks=row.high_breaks,
        duration_seconds=row.duration_seconds,
        quarantine_count=row.quarantine_count,
        internal_rows_loaded=row.internal_rows_loaded,
        external_rows_loaded=row.external_rows_loaded,
    )


@router.post("/", response_model=RunCreatedResponse, status_code=201)
def create_run(
    body: RunCreateRequest | None = None,
    settings: Settings = Depends(inject_settings),
) -> RunCreatedResponse:
    """Execute the full pipeline synchronously (suitable for dev-sized CSVs)."""

    as_of = body.as_of if body else None
    try:
        result = run_pipeline(
            internal_path=settings.internal_trades_path,
            external_path=settings.external_trades_path,
            quarantine_dir=settings.quarantine_dir,
            database_path=settings.database_path,
            as_of=as_of,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=400,
            detail="Input CSVs not found. Run `reconbot-run generate-data` or check paths in settings.",
        ) from exc

    s = result.summary
    summary = RunSummaryResponse(
        total_trades=s["total_trades"],
        matched=s["matched"],
        match_rate_pct=s["match_rate_pct"],
        total_breaks=s["total_breaks"],
        critical_breaks=s["critical_breaks"],
        high_breaks=s["high_breaks"],
        total_break_notional_usd=s["total_break_notional_usd"],
        quarantine_count=s["quarantine_count"],
        breaks_by_type=dict(s.get("breaks_by_type", {})),
    )

    return RunCreatedResponse(
        run_id=result.run_id,
        status="completed",
        duration_seconds=result.duration_seconds,
        quarantine_rows=result.quarantine_rows,
        internal_rows_loaded=result.internal_rows_loaded,
        external_rows_loaded=result.external_rows_loaded,
        summary=summary,
    )


@router.get("/", response_model=RunsListResponse)
def list_runs(
    limit: int = Query(50, ge=1, le=_MAX_PAGE),
    offset: int = Query(0, ge=0),
    repo: ReconRepository = Depends(inject_repository),
) -> RunsListResponse:
    rows = repo.list_runs(limit=limit, offset=offset)
    return RunsListResponse(
        items=[_run_to_out(r) for r in rows],
        limit=limit,
        offset=offset,
    )


@router.get("/{run_id}", response_model=RunOut)
def get_run(
    run_id: int,
    repo: ReconRepository = Depends(inject_repository),
) -> RunOut:
    row = repo.get_run(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return _run_to_out(row)


@router.get("/{run_id}/breaks", response_model=BreaksPageResponse)
def get_run_breaks(
    run_id: int,
    limit: int = Query(100, ge=1, le=_MAX_PAGE),
    offset: int = Query(0, ge=0),
    break_type: str | None = Query(None),
    severity: int | None = Query(None, ge=0, le=5),
    repo: ReconRepository = Depends(inject_repository),
) -> BreaksPageResponse:
    if repo.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found")

    total = repo.count_breaks(run_id, break_type=break_type, severity=severity)
    raw = repo.get_breaks_page(
        run_id,
        limit=limit,
        offset=offset,
        break_type=break_type,
        severity=severity,
    )
    items = [BreakRowOut.model_validate(r) for r in raw]
    return BreaksPageResponse(items=items, total=total, limit=limit, offset=offset)
