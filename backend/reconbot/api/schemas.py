"""API request/response models (Milestone 6)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    database_path: str
    database_ok: bool


class RunCreateRequest(BaseModel):
    as_of: date | None = Field(default=None, description="Business date for load + recon (default: today UTC)")


class RunSummaryResponse(BaseModel):
    total_trades: int
    matched: int
    match_rate_pct: float
    total_breaks: int
    critical_breaks: int
    high_breaks: int
    total_break_notional_usd: float
    quarantine_count: int
    breaks_by_type: dict[str, int] = Field(default_factory=dict)


class RunCreatedResponse(BaseModel):
    run_id: int
    status: str
    duration_seconds: float
    quarantine_rows: int
    internal_rows_loaded: int
    external_rows_loaded: int
    summary: RunSummaryResponse
    export_summary_csv: str | None = None
    export_breaks_csv: str | None = None


class ExportHandoffResponse(BaseModel):
    run_id: int
    summary_csv: str
    breaks_csv: str


class RunOut(BaseModel):
    id: int
    run_date: str
    run_timestamp: str
    status: str
    error_message: str | None = None
    total_trades: int
    matched: int
    match_rate_pct: float
    total_breaks: int
    critical_breaks: int
    high_breaks: int
    duration_seconds: float
    quarantine_count: int
    internal_rows_loaded: int | None = None
    external_rows_loaded: int | None = None


class RunsListResponse(BaseModel):
    items: list[RunOut]
    limit: int
    offset: int


class TrendPoint(BaseModel):
    run_id: int
    run_date: str
    run_timestamp: str
    match_rate_pct: float


class CounterpartyBreak(BaseModel):
    counterparty: str
    break_count: int


class BreakRowOut(BaseModel):
    model_config = {"from_attributes": False}

    id: int
    run_id: int
    trade_id: str
    break_type: str
    severity: int
    internal_price: float | None = None
    external_price: float | None = None
    price_delta: float | None = None
    internal_qty: int | None = None
    external_qty: int | None = None
    qty_delta: int | None = None
    notional_usd: float | None = None
    counterparty: str | None = None
    settlement_date: str | None = None
    resolved: int


class BreaksPageResponse(BaseModel):
    items: list[BreakRowOut]
    total: int
    limit: int
    offset: int
