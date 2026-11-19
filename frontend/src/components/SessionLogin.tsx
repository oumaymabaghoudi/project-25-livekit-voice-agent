import { useState } from 'react'
import type { FormEvent } from 'react'
import { signIn } from '../api'

type Props = {
  onSuccess: () => void
}

export function SessionLogin({ onSuccess }: Props) {
  const [passphrase, setPassphrase] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError('')

    try {
      await signIn(passphrase)
      setPassphrase('')
      onSuccess()
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to sign in right now.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form className="session-login" onSubmit={submit} data-testid="session-login">
      <label htmlFor="session-passphrase">Demo access code</label>
      <div className="session-login-row">
        <input
          id="session-passphrase"
          data-testid="session-passphrase"
          type="password"
          autoComplete="current-password"
          value={passphrase}
          onChange={(event) => setPassphrase(event.target.value)}
          required
        />
        <button
          type="submit"
          className="primary-button"
          data-testid="session-submit"
          disabled={submitting || !passphrase}
        >
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </div>
      {error ? (
        <p className="inline-alert" role="alert" data-testid="session-error">
          {error}
        </p>
      ) : null}
    </form>
  )
}
