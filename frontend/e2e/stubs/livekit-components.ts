import { createElement, useEffect } from 'react'
import type { ReactNode } from 'react'
import { disconnectRoom, setDisconnectHandler } from './livekit-client'

type RoomProps = {
  children?: ReactNode
  onConnected?: () => void
  onDisconnected?: () => void
  onError?: (error: Error) => void
}

export function LiveKitRoom({
  children,
  onConnected,
  onDisconnected,
}: RoomProps) {
  useEffect(() => {
    onConnected?.()
    setDisconnectHandler(() => onDisconnected?.())
    return () => setDisconnectHandler(null)
  }, [onConnected, onDisconnected])

  return createElement('div', { 'data-testid': 'livekit-room-stub' }, children)
}

export function useRoomContext() {
  return { on: () => {}, off: () => {}, disconnect: disconnectRoom }
}

export function useVoiceAssistant() {
  return {
    state: 'listening',
    audioTrack: undefined,
    agent: { identity: 'agent' },
  }
}

export function useLocalParticipant() {
  return { localParticipant: { identity: 'e2e-user' } }
}

export function useConnectionQualityIndicator() {
  return { quality: 'excellent' }
}

export function useTrackToggle() {
  return { buttonProps: {}, enabled: true, pending: false }
}

export function useMediaDeviceSelect() {
  return {
    devices: [],
    activeDeviceId: '',
    setActiveMediaDevice: async () => {},
  }
}

export function useTranscriptions() {
  return []
}

export function BarVisualizer() {
  return createElement('div', { 'data-testid': 'bar-visualizer' })
}

export function RoomAudioRenderer() {
  return null
}

export function StartAudio() {
  return null
}
