import { useEffect, useRef } from 'react'

export type TranscriptEntry = {
  id: string
  identity: string
  text: string
  timestamp: number
  final?: boolean
}

type Props = {
  items: TranscriptEntry[]
  localIdentity: string
  agentIdentity?: string
}

export function TranscriptPanel({
  items,
  localIdentity,
  agentIdentity,
}: Props) {
  const listRef = useRef<HTMLOListElement>(null)

  useEffect(() => {
    const node = listRef.current
    if (node) {
      node.scrollTop = node.scrollHeight
    }
  }, [items])

  return (
    <section className="transcript" aria-label="Live transcript">
      <div className="transcript-heading">
        <h3>Live transcript</h3>
        <span className="transcript-count">{items.length} turns</span>
      </div>

      {items.length === 0 ? (
        <p className="muted transcript-empty">
          The conversation appears here as soon as the agent starts talking.
        </p>
      ) : (
        <ol className="transcript-list" ref={listRef} aria-live="polite">
          {items.map((item) => {
            const isLocal = item.identity === localIdentity
            const isAgent =
              Boolean(agentIdentity) && item.identity === agentIdentity

            return (
              <li
                key={item.id}
                className={`transcript-line ${
                  isLocal ? 'from-user' : isAgent ? 'from-agent' : ''
                }`}
              >
                <span className="transcript-speaker">
                  {isLocal ? 'You' : isAgent ? 'Agent' : 'Participant'}
                </span>
                <span className="transcript-text">{item.text}</span>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}
