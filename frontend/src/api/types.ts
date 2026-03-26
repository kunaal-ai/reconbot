/** Mirrors backend Pydantic schemas for `/runs`, `/metrics`, `/health`. */

export type HealthResponse = {
  status: string
  database_path: string
  database_ok: boolean
}

export type RunSummaryResponse = {
  total_trades: number
  matched: number
  match_rate_pct: number
  total_breaks: number
  critical_breaks: number
  high_breaks: number
  total_break_notional_usd: number
  quarantine_count: number
  breaks_by_type: Record<string, number>
}

export type RunCreatedResponse = {
  run_id: number
  status: string
  duration_seconds: number
  quarantine_rows: number
  internal_rows_loaded: number
  external_rows_loaded: number
  summary: RunSummaryResponse
  export_summary_csv?: string | null
  export_breaks_csv?: string | null
}

export type RunOut = {
  id: number
  run_date: string
  run_timestamp: string
  status: string
  error_message: string | null
  total_trades: number
  matched: number
  match_rate_pct: number
  total_breaks: number
  critical_breaks: number
  high_breaks: number
  duration_seconds: number
  quarantine_count: number
  internal_rows_loaded: number | null
  external_rows_loaded: number | null
}

export type RunsListResponse = {
  items: RunOut[]
  limit: number
  offset: number
}

export type TrendPoint = {
  run_id: number
  run_date: string
  run_timestamp: string
  match_rate_pct: number
}

export type CounterpartyBreak = {
  counterparty: string
  break_count: number
}

export type BreakRowOut = {
  id: number
  run_id: number
  trade_id: string
  break_type: string
  severity: number
  internal_price: number | null
  external_price: number | null
  price_delta: number | null
  internal_qty: number | null
  external_qty: number | null
  qty_delta: number | null
  notional_usd: number | null
  counterparty: string | null
  settlement_date: string | null
  resolved: number
}

export type BreaksPageResponse = {
  items: BreakRowOut[]
  total: number
  limit: number
  offset: number
}
