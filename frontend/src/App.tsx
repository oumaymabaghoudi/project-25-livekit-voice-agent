import { useEffect, useState } from 'react'
import {
  LiveKitRoom,
  RoomAudioRenderer,
  ControlBar,
  StartAudio,
  useVoiceAssistant,
} from '@livekit/components-react'

import '@livekit/components-styles'
import './App.css'

type Reservation = {
  id: number
  name: string
  date: string
  time: string
}

type VoiceSession = {
  serverUrl: string
  token: string
}

function VoiceStatus() {
  const { state } = useVoiceAssistant()

  return (
    <div className="voice-status">
      <p>AI Agent Status: <strong>{state}</strong></p>
      <p>Speak naturally to book an appointment.</p>
    </div>
  )
}

function App() {
  const [reservations, setReservations] = useState<Reservation[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [voiceSession, setVoiceSession] = useState<VoiceSession | null>(null)
  const [connecting, setConnecting] = useState(false)
  const [voiceError, setVoiceError] = useState('')

  async function loadReservations() {
    setLoading(true)
    setError('')

    try {
      const response = await fetch('/api/reservations')

      if (!response.ok) {
        throw new Error('Backend unavailable')
      }

      const data: Reservation[] = await response.json()
      setReservations(data)
    } catch {
      setError('Impossible de charger les réservations.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadReservations()
  }, [])

  async function startVoiceAssistant() {
    setConnecting(true)
    setVoiceError('')

    try {
      const response = await fetch('/api/token', {
        method: 'POST',
      })

      if (!response.ok) {
        throw new Error('Cannot create LiveKit session')
      }

      const data = await response.json()

      if (!data.server_url || !data.participant_token) {
        throw new Error('Invalid token response')
      }

      setVoiceSession({
        serverUrl: data.server_url,
        token: data.participant_token,
      })
    } catch {
      setVoiceError('Unable to connect to the voice assistant.')
    } finally {
      setConnecting(false)
    }
  }

  return (
    <main className="dashboard">
      <header>
        <div>
          <span className="eyebrow">PROJECT 25 · LIVEKIT</span>
          <h1>Reservation Dashboard</h1>
          <p>Manage appointments created by your AI voice agent.</p>
        </div>

        <button onClick={() => void loadReservations()}>
          Refresh
        </button>
      </header>

      <section className="voice-panel">
        <h2>AI Voice Assistant</h2>

        {!voiceSession ? (
          <>
            <p>Start a real-time conversation with our AI assistant.</p>

            <button
              disabled={connecting}
              onClick={() => void startVoiceAssistant()}
            >
              {connecting ? 'Connecting...' : 'Start Voice Assistant'}
            </button>
          </>
        ) : (
          <LiveKitRoom
            token={voiceSession.token}
            serverUrl={voiceSession.serverUrl}
            connect={true}
            audio={true}
            video={false}
            onDisconnected={() => {
              setVoiceSession(null)
              void loadReservations()
            }}
            onError={(err) => {
              setVoiceError(err.message)
              setVoiceSession(null)
            }}
            data-lk-theme="default"
          >
            <VoiceStatus />

            <RoomAudioRenderer />

            <StartAudio label="Enable audio playback" />

            <ControlBar
              controls={{
                microphone: true,
                camera: false,
                screenShare: false,
                chat: false,
                leave: true,
              }}
            />
          </LiveKitRoom>
        )}

        {voiceError && <p role="alert">{voiceError}</p>}
      </section>

      <section className="summary">
        <span>Total reservations</span>
        <strong>{reservations.length}</strong>
      </section>

      <section className="reservations">
        <h2>Appointments</h2>

        {loading ? (
          <p>Loading reservations...</p>
        ) : error ? (
          <p role="alert">{error}</p>
        ) : reservations.length === 0 ? (
          <p>No reservations yet.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Customer</th>
                <th>Date</th>
                <th>Time</th>
              </tr>
            </thead>

            <tbody>
              {reservations.map((reservation) => (
                <tr key={reservation.id}>
                  <td>#{reservation.id}</td>
                  <td>{reservation.name}</td>
                  <td>{reservation.date}</td>
                  <td>{reservation.time}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  )
}

export default App