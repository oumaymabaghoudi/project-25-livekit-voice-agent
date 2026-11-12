import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchReservations } from '../api'
import type { Reservation } from '../types'

type Options = {
  active?: boolean
  pollMs?: number
}

export function useReservations({ active = false, pollMs = 5000 }: Options = {}) {
  const [reservations, setReservations] = useState<Reservation[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const mounted = useRef(true)
  const inFlight = useRef(false)

  const load = useCallback(async (silent = false) => {
    if (inFlight.current) {
      return
    }

    inFlight.current = true

    try {
      const data = await fetchReservations()
      if (!mounted.current) {
        return
      }
      setReservations(data)
      setError('')
      setLastUpdated(new Date())
    } catch (err) {
      if (!mounted.current) {
        return
      }
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load reservations.',
      )
    } finally {
      inFlight.current = false
      if (mounted.current && !silent) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    mounted.current = true
    queueMicrotask(() => {
      void load()
    })

    return () => {
      mounted.current = false
    }
  }, [load])

  useEffect(() => {
    if (!active) {
      return
    }

    const interval = window.setInterval(() => {
      void load(true)
    }, pollMs)

    return () => {
      window.clearInterval(interval)
    }
  }, [active, load, pollMs])

  useEffect(() => {
    const onFocus = () => {
      void load(true)
    }

    window.addEventListener('focus', onFocus)
    return () => {
      window.removeEventListener('focus', onFocus)
    }
  }, [load])

  const refresh = useCallback(() => {
    if (inFlight.current) {
      return Promise.resolve()
    }
    setLoading(true)
    return load(false)
  }, [load])

  return {
    reservations,
    loading,
    error,
    lastUpdated,
    refresh,
    refreshSilently: () => load(true),
  }
}
