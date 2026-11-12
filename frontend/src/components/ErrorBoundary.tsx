import { Component, type ErrorInfo, type ReactNode } from 'react'

type Props = {
  children: ReactNode
  title?: string
  description?: string
  resetLabel?: string
  onReset?: () => void
}

type State = {
  error: Error | null
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Voice UI error boundary caught an error', error, info)
  }

  private reset = () => {
    this.setState({ error: null })
    this.props.onReset?.()
  }

  render() {
    if (this.state.error) {
      return (
        <section className="card voice-fallback" role="alert">
          <p className="eyebrow">Voice assistant</p>
          <h2>{this.props.title ?? 'Something went wrong'}</h2>
          <p>
            {this.props.description ??
              'The voice interface hit an unexpected error. The rest of the dashboard is still available.'}
          </p>
          <button
            type="button"
            className="primary-button"
            onClick={this.reset}
          >
            {this.props.resetLabel ?? 'Try again'}
          </button>
        </section>
      )
    }

    return this.props.children
  }
}
