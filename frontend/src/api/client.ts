import type {
  BreaksPageResponse,
  CounterpartyBreak,
  HealthResponse,
  RunCreatedResponse,
  RunsListResponse,
  TrendPoint,
} from './types'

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
