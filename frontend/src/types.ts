export type Reservation = {
  id: number
  name: string
  date: string
  time: string
  session_id?: string | null
  created_at?: string | null
}

export type TokenResponse = {
  server_url: string
  participant_token: string
  room_name?: string
  participant_identity?: string
}

export type VoiceSession = {
  serverUrl: string
  token: string
  roomName?: string
}

export type SessionStatus = {
  auth_required: boolean
  authenticated: boolean
}
