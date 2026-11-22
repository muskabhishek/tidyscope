import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

/** Keeps a rendering bug in one view from blanking the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("View crashed:", error, info.componentStack);
  }

  componentDidUpdate(prev: { resetKey?: string }) {
    // Navigating elsewhere (new tab/session) gives the view another chance.
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-line bg-surface p-6 text-center">
        <div className="text-lg font-semibold">Something went wrong in this view</div>
        <p className="mt-2 text-sm text-ink-2">
          Your data is safe on the server. Try another tab, or reload the page.
        </p>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-surface-2 p-2 text-left text-xs text-ink-3">{this.state.error.message}</pre>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="mt-4 rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-hover"
        >
          Reload
        </button>
      </div>
    );
  }
}
