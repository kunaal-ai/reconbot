/** Types + HTTP client for the ReconBot API (single module for a smaller frontend surface). */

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

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'

async function parseError(res: Response): Promise<string> {
  try {
    const j = (await res.json()) as { detail?: string | Array<{ msg?: string }> }
    if (typeof j.detail === 'string') return j.detail
    if (Array.isArray(j.detail)) return j.detail.map((d) => d.msg ?? '').join('; ')
  } catch {
    /* ignore */
  }
  return res.statusText || `HTTP ${res.status}`
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(await parseError(res))
  return res.json() as Promise<T>
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json() as Promise<T>
}

export function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>('/health')
}

export function fetchRuns(limit = 50, offset = 0): Promise<RunsListResponse> {
  const q = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return getJson<RunsListResponse>(`/runs/?${q}`)
}

export function createRun(asOf: string | null): Promise<RunCreatedResponse> {
  return postJson<RunCreatedResponse>(
    '/runs/',
    asOf ? { as_of: asOf } : {},
  )
}

export function fetchTrend(days: number): Promise<TrendPoint[]> {
  const q = new URLSearchParams({ days: String(days) })
  return getJson<TrendPoint[]>(`/metrics/trend?${q}`)
}

export function fetchCounterparties(
  runId: number,
  limit = 8,
): Promise<CounterpartyBreak[]> {
  const q = new URLSearchParams({
    run_id: String(runId),
    limit: String(limit),
  })
  return getJson<CounterpartyBreak[]>(`/metrics/counterparties?${q}`)
}

export function fetchBreaksPage(
  runId: number,
  limit: number,
  offset: number,
  breakType: string | null,
  severity: number | null,
): Promise<BreaksPageResponse> {
  const q = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (breakType) q.set('break_type', breakType)
  if (severity !== null) q.set('severity', String(severity))
  return getJson<BreaksPageResponse>(`/runs/${runId}/breaks?${q}`)
}
