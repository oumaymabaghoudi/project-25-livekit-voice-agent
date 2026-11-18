import type { Reservation } from '../types'

type Props = {
  reservations: Reservation[]
  loading: boolean
  error: string
  onRefresh: () => void
}

function formatDate(value: string): string {
  const parts = value.split('-').map(Number)
  if (parts.length !== 3 || parts.some(Number.isNaN)) {
    return value
  }
  const date = new Date(parts[0], parts[1] - 1, parts[2])
  return date.toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  })
}

function formatBooked(value?: string | null): string {
  if (!value) {
    return '—'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function ReservationTable({
  reservations,
  loading,
  error,
  onRefresh,
}: Props) {
  return (
    <section className="card reservations-card" aria-labelledby="bookings-heading">
      <div className="card-heading">
        <div>
          <p className="eyebrow">Bookings</p>
          <h2 id="bookings-heading">Appointments</h2>
        </div>
        <button
          type="button"
          className="ghost-button"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {error ? (
        <div className="inline-alert" role="alert">
          <span>{error}</span>
          <button type="button" className="text-button" onClick={onRefresh}>
            Try again
          </button>
        </div>
      ) : null}

      {loading && reservations.length === 0 ? (
        <div className="skeleton-list" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      ) : reservations.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon" aria-hidden="true" />
          <h3>No appointments yet</h3>
          <p>
            Start a voice conversation and confirm a booking. It will appear
            here immediately after the agent saves it.
          </p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="reservation-table" aria-busy={loading}>
            <thead>
              <tr>
                <th scope="col">Ref</th>
                <th scope="col">Customer</th>
                <th scope="col">Date</th>
                <th scope="col">Time</th>
                <th scope="col">Booked</th>
              </tr>
            </thead>
            <tbody>
              {reservations.map((reservation) => (
                <tr key={reservation.id}>
                  <td data-label="Ref">
                    <span className="ref">#{reservation.id}</span>
                  </td>
                  <td data-label="Customer">
                    <span className="customer">{reservation.name}</span>
                    {reservation.session_id ? (
                      <span className="source-tag">Voice</span>
                    ) : null}
                  </td>
                  <td data-label="Date">{formatDate(reservation.date)}</td>
                  <td data-label="Time">
                    <span className="time-pill">{reservation.time}</span>
                  </td>
                  <td data-label="Booked">
                    {formatBooked(reservation.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
