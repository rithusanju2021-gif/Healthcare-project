import React from "react";

export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="container" style={{ maxWidth: 520, margin: "3rem auto" }}>
          <div className="card stack" style={{ textAlign: "center", padding: "2rem" }}>
            <h1 style={{ fontSize: "1.35rem", margin: 0 }}>Something went wrong</h1>
            <p style={{ margin: 0, color: "var(--muted)", fontSize: ".9rem" }}>
              We encountered an unexpected display error. Your account data and saved conversations remain safe.
            </p>
            <div className="row" style={{ justifyContent: "center" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => window.location.assign("/")}
              >
                Reload Arogya AI
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
