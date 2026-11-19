import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { LiveKitRoom } from '@livekit/components-react'
import { createVoiceSession, getSessionStatus, signOut } from '../api'
import type { SessionStatus, VoiceSession } from '../types'
import { ErrorBoundary } from './ErrorBoundary'
import { SessionLogin } from './SessionLogin'

const AssistantSession = lazy(() =>
  import('./AssistantSession').then((module) => ({
    default: module.AssistantSession,
  })),
)

type Props = {
  onConnectionChange: (connected: boolean) => void
  onSessionEnd: () => void
}

export function VoicePanel({ onConnectionChange, onSessionEnd }: Props) {
  const [session, setSession] = useState<VoiceSession | null>(null)
  const [sessionStatus, setSessionStatus] = useState<SessionStatus | null>(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const ended = useRef(false)

  useEffect(() => {
    let active = true
    getSessionStatus()
      .then((status) => {
        if (active) setSessionStatus(status)
      })
      .catch(() => {
        if (active) {
          setSessionStatus({ auth_required: false, authenticated: true })
        }
      })
    return () => {
      active = false
    }
  }, [])

  async function logout() {
    try {
      await signOut()
      setSessionStatus({ auth_required: true, authenticated: false })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign out.')
    }
  }

  async function startSession() {
    if (!sessionStatus?.authenticated) {
      return
    }
    setStarting(true)
    setError('')
    ended.current = false

    try {
      const nextSession = await createVoiceSession()
      setSession(nextSession)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to connect to the voice assistant.',
      )
    } finally {
      setStarting(false)
    }
  }

  function finishSession(message?: string) {
    if (ended.current) {
      return
    }
    ended.current = true
    if (message) {
      setError(message)
    }
    setSession(null)
    onConnectionChange(false)
    onSessionEnd()
  }

  return (
    <section
      className={`card voice-card ${session ? 'is-live' : ''}`}
      aria-label="Voice assistant"
    >
      {!session ? (
        <>
          <div className="card-heading">
            <div>
              <p className="eyebrow">Real-time voice</p>
              <h2 id="voice-heading">Talk to the reservation agent</h2>
            </div>
            <span className="live-badge">
              <span className="status-dot" aria-hidden="true" />
              LiveKit
            </span>
          </div>

          {sessionStatus && !sessionStatus.authenticated ? (
            <SessionLogin
              onSuccess={() =>
                setSessionStatus({ ...sessionStatus, authenticated: true })
              }
            />
          ) : null}

          {sessionStatus?.auth_required && sessionStatus.authenticated ? (
            <button
              type="button"
              className="ghost-button session-signout"
              data-testid="session-signout"
              onClick={() => void logout()}
            >
              Sign out
            </button>
          ) : null}

          <div className="voice-hero">
            <div className="voice-hero-main">
              <div className="voice-orb" aria-hidden="true">
                <span />
                <span />
                <span />
              </div>
              <div className="voice-hero-copy">
                <p className="eyebrow">LiveKit · WebRTC</p>
                <h3>Ready when you are</h3>
                <p>
                  Start a live conversation. The agent can check availability
                  and create a reservation, but only after you confirm the
                  details.
                </p>
              </div>
            </div>

            <div className="voice-features">
              <span>Streaming voice</span>
              <span>Live transcript</span>
              <span>Booking tools</span>
            </div>

            <button
              type="button"
              className="primary-button voice-start-button"
              onClick={() => void startSession()}
              data-testid="voice-start"
              disabled={starting || !sessionStatus?.authenticated}
            >
              <span className="voice-start-icon" aria-hidden="true" />
              {starting
                ? 'Connecting…'
                : sessionStatus?.authenticated
                  ? 'Start voice assistant'
                  : 'Sign in to start'}
            </button>

            <p className="voice-note">
              Allow microphone access when prompted. Headphones reduce echo and
              make interruptions work better.
            </p>
          </div>
        </>
      ) : (
        <LiveKitRoom
          token={session.token}
          serverUrl={session.serverUrl}
          connect
          audio
          video={false}
          onConnected={() => {
            ended.current = false
            onConnectionChange(true)
          }}
          onDisconnected={() => finishSession()}
          onError={(err) => finishSession(err.message)}
          onMediaDeviceFailure={(_failure, kind) => {
            const label = kind === 'audioinput' ? 'microphone' : 'device'
            setError(
              `Could not access the ${label}. Check browser permissions and try again.`,
            )
          }}
          data-lk-theme="default"
        >
          <ErrorBoundary
            title="Voice session error"
            description="The call hit an unexpected UI error. You can restart the voice session without losing the dashboard."
            resetLabel="Restart voice session"
            onReset={() =>
              finishSession(
                'The voice session hit an unexpected error. Please start again.',
              )
            }
          >
            <Suspense fallback={<p className="voice-note">Loading call console…</p>}>
              <AssistantSession />
            </Suspense>
          </ErrorBoundary>
        </LiveKitRoom>
      )}

      {error ? (
        <p className="inline-alert" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  )
}
