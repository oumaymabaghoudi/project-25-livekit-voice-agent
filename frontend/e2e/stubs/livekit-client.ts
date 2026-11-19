type DisconnectHandler = () => void

let handler: DisconnectHandler | null = null

export function setDisconnectHandler(next: DisconnectHandler | null): void {
  handler = next
}

export async function disconnectRoom(): Promise<void> {
  handler?.()
}

export const RoomEvent = {
  TranscriptionReceived: 'transcriptionReceived',
}

export const Track = {
  Source: {
    Microphone: 'microphone',
  },
}

export type Participant = { identity: string }
export type TranscriptionSegment = {
  id: string
  text: string
  firstReceivedTime: number
  final: boolean
}
