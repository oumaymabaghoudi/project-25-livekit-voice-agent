import { useMemo, useState } from 'react'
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
import type { TextStreamData } from '@livekit/components-react'
import { Track } from 'livekit-client'
import { TranscriptPanel } from './TranscriptPanel'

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

function useVisibleTranscript(): TextStreamData[] {
  const transcriptions = useTranscriptions()

  return useMemo(() => {
    const hasFinalFlag = transcriptions.some(
      (item) =>
        item.streamInfo.attributes?.['lk.transcription_final'] !== undefined,
    )
    const selected = hasFinalFlag
      ? transcriptions.filter(
          (item) =>
            item.streamInfo.attributes?.['lk.transcription_final'] === 'true',
        )
      : transcriptions

    const unique = new Map<string, TextStreamData>()
    for (const item of selected) {
      unique.set(item.streamInfo.id, item)
    }

    return [...unique.values()]
      .sort((a, b) => a.streamInfo.timestamp - b.streamInfo.timestamp)
      .slice(-12)
  }, [transcriptions])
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

  const mic = useTrackToggle({
    source: Track.Source.Microphone,
    onChange: () => setDeviceError(''),
  })
  const { devices, activeDeviceId, setActiveMediaDevice } =
    useMediaDeviceSelect({ kind: 'audioinput' })

  const status = STATUS_LABELS[state] ?? {
    label: state,
    tone: 'neutral',
  }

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
    <div className="assistant-session">
      <div className="assistant-stage">
        <div className={`status-pill tone-${status.tone}`} role="status">
          <span className="status-dot" aria-hidden="true" />
          {status.label}
        </div>

        <BarVisualizer
          state={state}
          barCount={7}
          trackRef={audioTrack}
          className="visualizer"
        />

        <p className="assistant-hint">{hint}</p>
      </div>

      <div className="assistant-controls">
        <button
          {...mic.buttonProps}
          type="button"
          className={`control-button ${mic.enabled ? 'is-on' : 'is-off'}`}
          disabled={mic.pending}
          aria-label={mic.enabled ? 'Mute microphone' : 'Unmute microphone'}
        >
          <span className={`mic-icon ${mic.enabled ? 'on' : 'off'}`} />
          {mic.enabled ? 'Mute' : 'Unmute'}
        </button>

        <label className="device-picker">
          <span>Microphone</span>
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
              <option value="">No microphone found</option>
            ) : (
              devices.map((device, index) => (
                <option key={device.deviceId} value={device.deviceId}>
                  {device.label || `Microphone ${index + 1}`}
                </option>
              ))
            )}
          </select>
        </label>

        <span className={`quality quality-${quality}`}>
          Network: {quality}
        </span>

        <button
          type="button"
          className="control-button danger"
          onClick={() => void endCall()}
        >
          End call
        </button>
      </div>

      {deviceError ? (
        <p className="inline-alert" role="alert">
          {deviceError}
        </p>
      ) : null}

      <TranscriptPanel
        items={transcript}
        localIdentity={localParticipant.identity}
        agentIdentity={agent?.identity}
      />

      <RoomAudioRenderer />
      <StartAudio
        label="Enable audio playback"
        className="start-audio"
      />
    </div>
  )
}
