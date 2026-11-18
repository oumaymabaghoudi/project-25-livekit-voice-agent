import { useEffect, useMemo, useState } from 'react'
import {
  BarVisualizer,
  RoomAudioRenderer,
  StartAudio,
  useConnectionQualityIndicator,
  useLocalParticipant,
  useMediaDeviceSelect,
  useRoomContext,
  useTrackToggle,
  useTranscriptions,
  useVoiceAssistant,
} from '@livekit/components-react'
import { RoomEvent, Track } from 'livekit-client'
import type { Participant, TranscriptionSegment } from 'livekit-client'
import {
  TranscriptPanel,
  type TranscriptEntry,
} from './TranscriptPanel'

const STATUS_LABELS: Record<string, { label: string; tone: string }> = {
  connecting: { label: 'Connecting', tone: 'pending' },
  'pre-connect-buffering': { label: 'Warming up', tone: 'pending' },
  initializing: { label: 'Warming up', tone: 'pending' },
  idle: { label: 'Ready', tone: 'ready' },
  listening: { label: 'Listening', tone: 'live' },
  thinking: { label: 'Thinking', tone: 'thinking' },
  speaking: { label: 'Speaking', tone: 'speaking' },
  failed: { label: 'Connection failed', tone: 'error' },
  disconnected: { label: 'Disconnected', tone: 'error' },
}

function useVisibleTranscript(): TranscriptEntry[] {
  const room = useRoomContext()
  const streamTranscriptions = useTranscriptions()
  const [legacyTranscriptions, setLegacyTranscriptions] = useState<
    Map<string, TranscriptEntry>
  >(() => new Map())

  useEffect(() => {
    function handleTranscription(
      segments: TranscriptionSegment[],
      participant?: Participant,
    ) {
      if (!participant) {
        return
      }

      setLegacyTranscriptions((current) => {
        const next = new Map(current)
        for (const segment of segments) {
          const id = `${participant.identity}:${segment.id}`
          next.set(id, {
            id,
            identity: participant.identity,
            text: segment.text,
            timestamp: segment.firstReceivedTime,
            final: segment.final,
          })
        }
        return next
      })
    }

    room.on(RoomEvent.TranscriptionReceived, handleTranscription)
    return () => {
      room.off(RoomEvent.TranscriptionReceived, handleTranscription)
    }
  }, [room])

  return useMemo(() => {
    const streamEntries: TranscriptEntry[] = streamTranscriptions.map((item) => {
      const identity = item.participantInfo.identity
      const segmentId = item.streamInfo.attributes?.['lk.segment_id']

      return {
        id: segmentId ? `${identity}:${segmentId}` : item.streamInfo.id,
        identity,
        text: item.text,
        timestamp: item.streamInfo.timestamp,
        final:
          item.streamInfo.attributes?.['lk.transcription_final'] === undefined
            ? undefined
            : item.streamInfo.attributes['lk.transcription_final'] === 'true',
      }
    })
    const streamIdentities = new Set(streamEntries.map((item) => item.identity))
    const entries = [
      ...streamEntries,
      ...[...legacyTranscriptions.values()].filter(
        (item) => !streamIdentities.has(item.identity),
      ),
    ]
    const hasFinalFlag = entries.some((item) => item.final !== undefined)
    const selected = hasFinalFlag
      ? entries.filter((item) => item.final === true)
      : entries
    const unique = new Map<string, TranscriptEntry>()

    for (const item of selected) {
      unique.set(item.id, item)
    }

    return [...unique.values()]
      .sort((a, b) => a.timestamp - b.timestamp)
      .slice(-12)
  }, [legacyTranscriptions, streamTranscriptions])
}

function formatDuration(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}

function MicIcon({ off = false }: { off?: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0" />
      <path d="M12 18v3" />
      {off ? <path d="M4 4l16 16" /> : null}
    </svg>
  )
}

function TranscriptIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 6h16M4 12h10M4 18h7" />
      <path d="M17 15l3 3-3 3" />
    </svg>
  )
}

function PhoneIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M2.25 6.75c0 8.28 6.72 15 15 15h2.25a2.25 2.25 0 0 0 2.25-2.25v-1.37c0-.52-.35-.97-.85-1.09l-4.42-1.11c-.44-.11-.9.06-1.18.42l-.97 1.29c-.28.38-.77.54-1.21.38a12.04 12.04 0 0 1-7.14-7.14c-.16-.44 0-.93.38-1.21l1.29-.97c.36-.28.53-.74.42-1.18L6.96 3.1a1.13 1.13 0 0 0-1.09-.85H4.5A2.25 2.25 0 0 0 2.25 4.5v2.25Z" />
    </svg>
  )
}

export function AssistantSession() {
  const room = useRoomContext()
  const { state, audioTrack, agent } = useVoiceAssistant()
  const { localParticipant } = useLocalParticipant()
  const { quality } = useConnectionQualityIndicator({
    participant: localParticipant,
  })
  const transcript = useVisibleTranscript()
  const [deviceError, setDeviceError] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [showTranscript, setShowTranscript] = useState(false)

  const mic = useTrackToggle({
    source: Track.Source.Microphone,
    onChange: () => setDeviceError(''),
  })
  const { devices, activeDeviceId, setActiveMediaDevice } =
    useMediaDeviceSelect({ kind: 'audioinput' })

  useEffect(() => {
    const startedAt = Date.now()
    const interval = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000))
    }, 1000)

    return () => window.clearInterval(interval)
  }, [])

  const status = STATUS_LABELS[state] ?? {
    label: state,
    tone: 'neutral',
  }
  const latest = transcript[transcript.length - 1]
  const latestSpeaker =
    latest?.identity === localParticipant.identity ? 'You' : 'Agent'

  const hint =
    state === 'failed' || state === 'disconnected'
      ? 'The voice connection ended. End the call and start a new session.'
      : !agent
        ? 'Waiting for the agent to join the room. Your microphone is ready.'
        : state === 'speaking'
          ? 'You can interrupt the agent at any time.'
          : state === 'thinking'
            ? 'The agent is checking the booking system.'
            : 'Speak naturally. Say “book an appointment” to get started.'

  async function endCall() {
    await room.disconnect()
  }

  return (
    <div className="call-console">
      <div className="call-topbar">
        <span className="call-live">
          <span className="call-live-dot" />
          Live
        </span>
        <span className="call-timer">{formatDuration(elapsed)}</span>
        <span className={`call-network net-${quality}`}>
          Network {quality}
        </span>
      </div>

      <div className="call-stage">
        <div
          className={`call-status call-tone-${status.tone}`}
          role="status"
          aria-live="polite"
        >
          {status.label}
        </div>
        <BarVisualizer
          state={state}
          barCount={9}
          trackRef={audioTrack}
          className="call-visualizer"
        />
        <p className="call-hint">{hint}</p>
      </div>

      <div className="call-controls">
        <button
          {...mic.buttonProps}
          type="button"
          className={`call-button ${mic.enabled ? '' : 'is-off'}`}
          disabled={mic.pending}
          aria-label={mic.enabled ? 'Mute microphone' : 'Unmute microphone'}
        >
          <MicIcon off={!mic.enabled} />
          {mic.enabled ? 'Mute' : 'Unmute'}
        </button>

        <label className="call-device">
          <span>Mic</span>
          <select
            value={activeDeviceId}
            onChange={(event) => {
              void setActiveMediaDevice(event.target.value).catch(() => {
                setDeviceError('Could not switch microphone.')
              })
            }}
            disabled={devices.length === 0}
          >
            {devices.length === 0 ? (
              <option value="">No microphone</option>
            ) : (
              devices.map((device, index) => (
                <option key={device.deviceId} value={device.deviceId}>
                  {device.label || `Microphone ${index + 1}`}
                </option>
              ))
            )}
          </select>
        </label>

        <button
          type="button"
          className="call-button"
          onClick={() => setShowTranscript((visible) => !visible)}
          aria-expanded={showTranscript}
        >
          <TranscriptIcon />
          {showTranscript ? 'Hide' : 'Transcript'}
          {!showTranscript && transcript.length > 0 ? (
            <span className="call-count">{transcript.length}</span>
          ) : null}
        </button>

        <button
          type="button"
          className="call-button danger"
          onClick={() => void endCall()}
        >
          <PhoneIcon />
          End
        </button>
      </div>

      {deviceError ? (
        <p className="inline-alert" role="alert">
          {deviceError}
        </p>
      ) : null}

      {!showTranscript && latest ? (
        <p className="call-latest">
          <span>{latestSpeaker}</span>
          {latest.text}
        </p>
      ) : null}

      {showTranscript ? (
        <div className="call-transcript">
          <TranscriptPanel
            items={transcript}
            localIdentity={localParticipant.identity}
            agentIdentity={agent?.identity}
          />
        </div>
      ) : null}

      <RoomAudioRenderer />
      <StartAudio label="Enable audio playback" className="start-audio" />
    </div>
  )
}
