import { useCallback, useEffect, useState } from 'react'
import {
  createRun,
  fetchBreaksPage,
  fetchCounterparties,
  fetchHealth,
  fetchRuns,
  fetchTrend,
  type BreaksPageResponse,
  type CounterpartyBreak,
  type HealthResponse,
  type RunOut,
  type TrendPoint,
} from './api'
import './App.css'

const BREAKS_PAGE = 50

/** How long each step stays highlighted before the next (visual flow while waiting on the server). */
const RUN_STEP_ADVANCE_MS = 2_000

/** POST /runs/ pipeline order — matches backend. */
const RECON_PIPELINE_STEPS: readonly { title: string; detail: string }[] = [
  {
    title: 'Load trade files',
    detail:
      'Read internal and external CSVs from the paths the API is configured to use.',
  },
  {
    title: 'Validate and quarantine',
    detail:
      'Rows that fail checks are written to quarantine; clean rows move on.',
  },
  {
    title: 'Reconcile',
    detail:
      'Match internal vs external trades and classify breaks (price, qty, missing side, etc.).',
  },
  {
    title: 'Save results',
    detail:
      'Write this run’s summary and every break row to the reconciliation database.',
  },
]

type RunPipelinePanel =
  | { phase: 'idle' }
  | { phase: 'running'; activeStep: number }
  | {
      phase: 'complete'
      runId: number
      durationSeconds: number
      matched: number
      totalTrades: number
      matchRatePct: number
      totalBreaks: number
      quarantineRows: number
    }

function formatPct(n: number): string {
  return `${n.toFixed(2)}%`
}

function formatTs(iso: string): string {
  try {
    return new Date(iso).toLocaleString()
  } catch {
    return iso
  }
}

export default function App() {
  const [loadErr, setLoadErr] = useState<string | null>(null)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [runs, setRuns] = useState<RunOut[]>([])
  const [trend, setTrend] = useState<TrendPoint[]>([])
  const [trendDays, setTrendDays] = useState(14)
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null)
  const [breaks, setBreaks] = useState<BreaksPageResponse | null>(null)
  const [counterparties, setCounterparties] = useState<CounterpartyBreak[]>([])
  const [draftType, setDraftType] = useState('')
  const [draftSev, setDraftSev] = useState('')
  const [appliedType, setAppliedType] = useState<string | null>(null)
  const [appliedSev, setAppliedSev] = useState<number | null>(null)
  const [runPipelinePanel, setRunPipelinePanel] = useState<RunPipelinePanel>({
    phase: 'idle',
  })
  const [breaksBusy, setBreaksBusy] = useState(false)

  const runBusy = runPipelinePanel.phase === 'running'

  const refreshCore = useCallback(async () => {
    setLoadErr(null)
    try {
      const [h, r, t] = await Promise.all([
        fetchHealth(),
        fetchRuns(50, 0),
        fetchTrend(trendDays),
      ])
      setHealth(h)
      setRuns(r.items)
      setTrend(t)
      return r.items
    } catch (e) {
      setLoadErr(e instanceof Error ? e.message : String(e))
      return []
    }
  }, [trendDays])

  useEffect(() => {
    void refreshCore()
  }, [refreshCore])

  useEffect(() => {
    if (runPipelinePanel.phase !== 'running') return
    const id = window.setInterval(() => {
      setRunPipelinePanel((p) => {
        if (p.phase !== 'running') return p
        const max = RECON_PIPELINE_STEPS.length - 1
        if (p.activeStep >= max) return p
        return { phase: 'running', activeStep: p.activeStep + 1 }
      })
    }, RUN_STEP_ADVANCE_MS)
    return () => window.clearInterval(id)
  }, [runPipelinePanel.phase])

  useEffect(() => {
    if (runs.length === 0) {
      setSelectedRunId(null)
      return
    }
    if (selectedRunId === null) {
      setSelectedRunId(runs[0].id)
      return
    }
    if (!runs.some((r) => r.id === selectedRunId)) {
      setSelectedRunId(runs[0].id)
    }
  }, [runs, selectedRunId])

  const loadBreaksPageForRun = useCallback(
    async (runId: number, offset: number) => {
      setBreaksBusy(true)
      setLoadErr(null)
      try {
        const [page, cpty] = await Promise.all([
          fetchBreaksPage(
            runId,
            BREAKS_PAGE,
            offset,
            appliedType,
            appliedSev,
          ),
          fetchCounterparties(runId, 8),
        ])
        setBreaks(page)
        setCounterparties(cpty)
      } catch (e) {
        setLoadErr(e instanceof Error ? e.message : String(e))
      } finally {
        setBreaksBusy(false)
      }
    },
    [appliedType, appliedSev],
  )

  useEffect(() => {
    if (selectedRunId === null) {
      setBreaks(null)
      setCounterparties([])
      return
    }
    void loadBreaksPageForRun(selectedRunId, 0)
  }, [selectedRunId, appliedType, appliedSev, loadBreaksPageForRun])

  const selectedRun = runs.find((r) => r.id === selectedRunId) ?? null

  async function handleNewRun() {
    setLoadErr(null)
    setRunPipelinePanel({ phase: 'running', activeStep: 0 })
    try {
      const created = await createRun(null)
      await refreshCore()
      setSelectedRunId(created.run_id)
      const s = created.summary
      setRunPipelinePanel({
        phase: 'complete',
        runId: created.run_id,
        durationSeconds: created.duration_seconds,
        matched: s.matched,
        totalTrades: s.total_trades,
        matchRatePct: s.match_rate_pct,
        totalBreaks: s.total_breaks,
        quarantineRows: created.quarantine_rows,
      })
    } catch (e) {
      setRunPipelinePanel({ phase: 'idle' })
      setLoadErr(e instanceof Error ? e.message : String(e))
    }
  }

  function breaksPrev() {
    if (!breaks || !selectedRunId || breaks.offset <= 0) return
    void loadBreaksPageForRun(
      selectedRunId,
      Math.max(0, breaks.offset - BREAKS_PAGE),
    )
  }

  function breaksNext() {
    if (!breaks || !selectedRunId) return
    const next = breaks.offset + BREAKS_PAGE
    if (next >= breaks.total) return
    void loadBreaksPageForRun(selectedRunId, next)
  }

  function applyBreakFilters(e: React.FormEvent) {
    e.preventDefault()
    const t = draftType.trim() || null
    const parsed =
      draftSev === '' ? null : Number.parseInt(draftSev, 10)
    setAppliedType(t)
    setAppliedSev(
      parsed === null || Number.isNaN(parsed) ? null : parsed,
    )
  }

  return (
    <div className="dashboard">
      <header className="dash-header">
        <div className="dash-brand">
          <h1>ReconBot</h1>
          <p className="dash-tag">Trade reconciliation</p>
        </div>
        <div className="dash-health">
          {health ? (
            <>
              <span
                className={`status-dot ${health.database_ok ? 'ok' : 'bad'}`}
                title={health.database_path}
              />
              <span className="status-text">
                {health.database_ok ? 'Database OK' : 'Database issue'} ·{' '}
                {health.status}
              </span>
            </>
          ) : (
            <span className="status-text muted">Checking…</span>
          )}
        </div>
      </header>

      {loadErr && (
        <div className="banner-err" role="alert">
          {loadErr}
        </div>
      )}

      <div className="dash-toolbar">
        <button
          type="button"
          className="btn-primary"
          disabled={runBusy}
          onClick={() => void handleNewRun()}
        >
          {runBusy ? 'Running reconciliation…' : 'Run reconciliation now'}
        </button>
        <p className="toolbar-hint">
          Uses CSV paths from the API server (.env). First time? Run{' '}
          <code>reconbot-run generate-data</code> on the backend.
        </p>
      </div>

      {runPipelinePanel.phase !== 'idle' && (
        <section
          className="run-progress panel"
          role="status"
          aria-live="polite"
          aria-busy={runBusy}
        >
          <h2 className="run-progress-title">
            {runPipelinePanel.phase === 'running'
              ? 'Running reconciliation…'
              : 'Reconciliation finished'}
          </h2>
          <p className="run-progress-lead">
            {runPipelinePanel.phase === 'running'
              ? 'The server runs these steps in order (one request end-to-end). Highlight moves while we wait; checks appear when the run is saved.'
              : 'All pipeline steps completed for this run. Summary below stays until you run again.'}
          </p>
          <ul className="run-step-list">
            {RECON_PIPELINE_STEPS.map((step, i) => {
              let stepState: 'pending' | 'active' | 'done'
              if (runPipelinePanel.phase === 'complete') {
                stepState = 'done'
              } else if (runPipelinePanel.phase === 'running') {
                if (i < runPipelinePanel.activeStep) stepState = 'done'
                else if (i === runPipelinePanel.activeStep) stepState = 'active'
                else stepState = 'pending'
              } else {
                stepState = 'pending'
              }
              return (
                <li
                  key={step.title}
                  className={`run-step run-step--${stepState}`}
                  aria-label={`${step.title}: ${stepState}`}
                >
                  <span
                    className={
                      stepState === 'active'
                        ? 'run-step-glyph run-step-glyph--working'
                        : 'run-step-glyph'
                    }
                    aria-hidden="true"
                  >
                    {stepState === 'done' ? '✓' : null}
                  </span>
                  <div className="run-step-body">
                    <strong>{step.title}</strong>
                    <span className="run-progress-detail">{step.detail}</span>
                  </div>
                </li>
              )
            })}
          </ul>
          {runPipelinePanel.phase === 'running' && (
            <div
              className="run-progress-bar-track"
              aria-hidden="true"
              title="Waiting on server"
            >
              <div className="run-progress-bar-fill" />
            </div>
          )}
          {runPipelinePanel.phase === 'complete' && (
            <div className="run-progress-result" role="status">
              <strong>Run #{runPipelinePanel.runId}</strong>
              <span>
                {runPipelinePanel.durationSeconds.toFixed(2)}s ·{' '}
                {runPipelinePanel.matched.toLocaleString()} matched of{' '}
                {runPipelinePanel.totalTrades.toLocaleString()} trades (
                {formatPct(runPipelinePanel.matchRatePct)}) ·{' '}
                {runPipelinePanel.totalBreaks.toLocaleString()} breaks ·{' '}
                {runPipelinePanel.quarantineRows.toLocaleString()} quarantine rows
              </span>
            </div>
          )}
        </section>
      )}

      <section className="panel trend-panel">
        <div className="panel-head">
          <h2>Match rate trend</h2>
          <label className="inline-label">
            Days
            <select
              value={trendDays}
              onChange={(e) => setTrendDays(Number(e.target.value))}
            >
              <option value={7}>7</option>
              <option value={14}>14</option>
              <option value={30}>30</option>
            </select>
          </label>
        </div>
        {trend.length === 0 ? (
          <p className="muted">No runs in this window yet.</p>
        ) : (
          <div className="trend-bars" role="list">
            {trend.map((p) => (
              <div key={p.run_id} className="trend-row" role="listitem">
                <span className="trend-meta">
                  {p.run_date} · run #{p.run_id}
                </span>
                <div
                  className="trend-bar-wrap"
                  title={formatPct(p.match_rate_pct)}
                >
                  <div
                    className="trend-bar"
                    style={{
                      width: `${Math.min(100, Math.max(0, p.match_rate_pct))}%`,
                    }}
                  />
                </div>
                <span className="trend-pct">{formatPct(p.match_rate_pct)}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid-two">
        <section className="panel">
          <h2>Recent runs</h2>
          {runs.length === 0 ? (
            <p className="muted">No runs in the database.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Date</th>
                    <th>Match %</th>
                    <th>Breaks</th>
                    <th>Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr
                      key={r.id}
                      className={r.id === selectedRunId ? 'selected' : undefined}
                      onClick={() => setSelectedRunId(r.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          setSelectedRunId(r.id)
                        }
                      }}
                      tabIndex={0}
                      role="button"
                    >
                      <td>{r.id}</td>
                      <td>{r.run_date}</td>
                      <td>{formatPct(r.match_rate_pct)}</td>
                      <td>{r.total_breaks}</td>
                      <td>{r.duration_seconds.toFixed(2)}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="panel">
          <h2>Top counterparties (breaks)</h2>
          {!selectedRun ? (
            <p className="muted">Select a run.</p>
          ) : counterparties.length === 0 ? (
            <p className="muted">No break rows for this run.</p>
          ) : (
            <ul className="cpty-list">
              {counterparties.map((c) => (
                <li key={c.counterparty}>
                  <span>{c.counterparty}</span>
                  <span className="badge">{c.break_count}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {selectedRun && (
        <section className="panel run-summary">
          <h2>Run #{selectedRun.id} summary</h2>
          <dl className="kv">
            <dt>Started</dt>
            <dd>{formatTs(selectedRun.run_timestamp)}</dd>
            <dt>Trades</dt>
            <dd>{selectedRun.total_trades}</dd>
            <dt>Matched</dt>
            <dd>{selectedRun.matched}</dd>
            <dt>Quarantine rows</dt>
            <dd>{selectedRun.quarantine_count}</dd>
            <dt>Critical / high</dt>
            <dd>
              {selectedRun.critical_breaks} / {selectedRun.high_breaks}
            </dd>
          </dl>
        </section>
      )}

      <section className="panel">
        <div className="panel-head">
          <h2>Breaks</h2>
          <form className="break-filters" onSubmit={applyBreakFilters}>
            <input
              type="text"
              placeholder="Break type (e.g. BREAK_PRICE)"
              value={draftType}
              onChange={(e) => setDraftType(e.target.value)}
              aria-label="Break type filter"
            />
            <select
              value={draftSev}
              onChange={(e) => setDraftSev(e.target.value)}
              aria-label="Severity filter"
            >
              <option value="">Any severity</option>
              <option value="1">1</option>
              <option value="2">2</option>
              <option value="3">3</option>
              <option value="4">4</option>
              <option value="5">5</option>
            </select>
            <button type="submit" className="btn-secondary" disabled={breaksBusy}>
              Apply filters
            </button>
          </form>
        </div>

        {!selectedRunId || !breaks ? (
          <p className="muted">Select a run to load breaks.</p>
        ) : breaksBusy ? (
          <p className="muted">Loading breaks…</p>
        ) : (
          <>
            <p className="pager-info">
              Showing {breaks.offset + 1}–
              {Math.min(breaks.offset + breaks.items.length, breaks.total)} of{' '}
              {breaks.total}
            </p>
            <div className="table-wrap breaks-wrap">
              <table className="data-table breaks-table">
                <thead>
                  <tr>
                    <th>Trade ID</th>
                    <th>Type</th>
                    <th>Sev</th>
                    <th>Counterparty</th>
                    <th>Notional</th>
                  </tr>
                </thead>
                <tbody>
                  {breaks.items.map((b) => (
                    <tr key={b.id}>
                      <td className="mono">{b.trade_id}</td>
                      <td>{b.break_type}</td>
                      <td>{b.severity}</td>
                      <td>{b.counterparty ?? '—'}</td>
                      <td>
                        {b.notional_usd != null
                          ? b.notional_usd.toFixed(2)
                          : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pager">
              <button
                type="button"
                className="btn-secondary"
                disabled={breaks.offset <= 0 || breaksBusy}
                onClick={breaksPrev}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn-secondary"
                disabled={
                  breaksBusy || breaks.offset + BREAKS_PAGE >= breaks.total
                }
                onClick={breaksNext}
              >
                Next
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  )
}
