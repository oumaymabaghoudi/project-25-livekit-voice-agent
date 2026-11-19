import type {
  Reservation,
  SessionStatus,
  TokenResponse,
  VoiceSession,
} from './types'

const API_BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '')

async function errorMessage(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json()
    if (typeof data === 'object' && data !== null && 'detail' in data) {
      const detail = (data as { detail: unknown }).detail
      if (typeof detail === 'string' && detail.trim()) {
        return detail
      }
      if (Array.isArray(detail) && detail.length > 0) {
        const first = detail[0] as { msg?: unknown }
        if (typeof first.msg === 'string') {
          return first.msg
        }
      }
    }
  } catch {
    // Fall through to the status-based message.
  }
  return `The server returned ${response.status}.`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), 12000)

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: 'include',
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...init?.headers,
      },
    })

    if (!response.ok) {
      throw new Error(await errorMessage(response))
    }

    return (await response.json()) as T
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error('The server took too long to respond.')
    }
    throw error
  } finally {
    window.clearTimeout(timeout)
  }
}

export function fetchReservations(): Promise<Reservation[]> {
  return request<Reservation[]>('/api/reservations')
}

export function getSessionStatus(): Promise<SessionStatus> {
  return request<SessionStatus>('/api/session')
}

export async function signIn(passphrase: string): Promise<void> {
  await request('/api/session', {
    method: 'POST',
    body: JSON.stringify({ passphrase }),
  })
}

export async function signOut(): Promise<void> {
  await request('/api/logout', { method: 'POST' })
}

export async function createVoiceSession(): Promise<VoiceSession> {
  const data = await request<TokenResponse>('/api/token', { method: 'POST' })

  if (!data.server_url || !data.participant_token) {
    throw new Error('The backend returned an incomplete LiveKit token.')
  }

  return {
    serverUrl: data.server_url,
    token: data.participant_token,
    roomName: data.room_name,
  }
}
