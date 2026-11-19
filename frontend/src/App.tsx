import { lazy, Suspense, useMemo, useState } from 'react'
import '@livekit/components-styles'
import './App.css'
import { ErrorBoundary } from './components/ErrorBoundary'
import { ReservationTable } from './components/ReservationTable'
import { useReservations } from './hooks/useReservations'

const VoicePanel = lazy(() =>
  import('./components/VoicePanel').then((module) => ({
    default: module.VoicePanel,
  })),
)

function todayIso(): string {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: 'Africa/Tunis',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date())
  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value]),
  )
  return `${values.year}-${values.month}-${values.day}`
}

function App() {
  const [voiceActive, setVoiceActive] = useState(false)
  const { reservations, loading, error, lastUpdated, refresh } =
    useReservations({ active: voiceActive })

  const stats = useMemo(() => {
    const today = todayIso()
    const upcoming = reservations
      .filter((reservation) => reservation.date >= today)
      .sort((a, b) =>
        `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`),
      )

    return {
      total: reservations.length,
      today: reservations.filter((reservation) => reservation.date === today)
        .length,
      upcoming: upcoming.length,
      next: upcoming[0],
    }
  }, [reservations])

  const backendState = error ? 'offline' : loading ? 'checking' : 'online'

  return (
    <main className="dashboard">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            25
          </div>
          <div>
            <p className="eyebrow">Project 25 · LiveKit Agents</p>
            <h1>Reservation studio</h1>
            <p className="subtitle">
              A voice-first booking dashboard with a real-time AI receptionist.
            </p>
          </div>
        </div>

        <div className="topbar-actions">
          {voiceActive ? (
            <span className="live-badge">
              <span className="status-dot" aria-hidden="true" />
              Session live
            </span>
          ) : null}
          <span className={`backend-status is-${backendState}`}>
            <span className="status-dot" aria-hidden="true" />
            {backendState === 'online'
              ? 'Backend online'
              : backendState === 'checking'
                ? 'Checking backend'
                : 'Backend offline'}
          </span>
          <button
            type="button"
            className="ghost-button"
            onClick={() => void refresh()}
            disabled={loading}
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </header>

      <section className="stat-grid" aria-label="Reservation summary">
        <article className="stat-card">
          <span className="stat-label">Total appointments</span>
          <strong>{stats.total}</strong>
          <small>Saved by the agent and the API</small>
        </article>
        <article className="stat-card">
          <span className="stat-label">Upcoming</span>
          <strong>{stats.upcoming}</strong>
          <small>Today or later in Africa/Tunis</small>
        </article>
        <article className="stat-card">
          <span className="stat-label">Today</span>
          <strong>{stats.today}</strong>
          <small>Appointments scheduled for today</small>
        </article>
        <article className="stat-card accent">
          <span className="stat-label">Next appointment</span>
          <strong className="stat-next">
            {stats.next
              ? `${stats.next.date} · ${stats.next.time}`
              : 'None scheduled'}
          </strong>
          <small>
            {stats.next ? stats.next.name : 'Book one with the voice agent'}
          </small>
        </article>
      </section>

      <div className="workspace">
        <ErrorBoundary
          title="Voice panel unavailable"
          description="The dashboard and reservations are still working. Try loading the voice panel again."
          resetLabel="Retry voice panel"
        >
          <Suspense
            fallback={
              <div className="card voice-card" data-testid="voice-loading">
                <p className="voice-note">Loading voice panel…</p>
              </div>
            }
          >
            <VoicePanel
              onConnectionChange={setVoiceActive}
              onSessionEnd={() => void refresh()}
            />
          </Suspense>
        </ErrorBoundary>

        <aside className="side-column">
          <section className="card tips-card" aria-labelledby="tips-heading">
            <p className="eyebrow">Demo guide</p>
            <h2 id="tips-heading">Make the demo shine</h2>
            <ol className="tips-list">
              <li>
                <strong>Use headphones.</strong> It prevents echo and makes
                barge-in reliable.
              </li>
              <li>
                <strong>Speak naturally.</strong> Try: “I’d like to book an
                appointment for Friday at ten.”
              </li>
              <li>
                <strong>Confirm clearly.</strong> The agent only books after you
                explicitly say yes.
              </li>
              <li>
                <strong>Interrupt on purpose.</strong> Start speaking while the
                agent talks to show responsive turn-taking.
              </li>
            </ol>
          </section>

          <section className="card system-card" aria-labelledby="system-heading">
            <p className="eyebrow">System</p>
            <h2 id="system-heading">Pipeline status</h2>
            <dl className="system-list">
              <div>
                <dt>Speech to text</dt>
                <dd>AssemblyAI Universal</dd>
              </div>
              <div>
                <dt>Reasoning</dt>
                <dd>Gemma via LiveKit inference</dd>
              </div>
              <div>
                <dt>Voice</dt>
                <dd>Fish Audio S2.1 Pro</dd>
              </div>
              <div>
                <dt>Last sync</dt>
                <dd>
                  {lastUpdated
                    ? lastUpdated.toLocaleTimeString(undefined, {
                        hour: '2-digit',
                        minute: '2-digit',
                        second: '2-digit',
                      })
                    : 'Not synced yet'}
                </dd>
              </div>
            </dl>
          </section>
        </aside>
      </div>

      <ReservationTable
        reservations={reservations}
        loading={loading}
        error={error}
        onRefresh={() => void refresh()}
      />

      <footer className="footer">
        <span>Project 25 · LiveKit Agents · FastAPI · SQLite</span>
        <span>Latency target: under 500 ms per pipeline stage</span>
      </footer>
    </main>
  )
}

export default App
