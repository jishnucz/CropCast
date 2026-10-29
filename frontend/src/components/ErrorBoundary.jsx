/** Catches rendering errors in one page so the rest of the app keeps working. */
import { Component } from "react";
import { AlertTriangle } from "lucide-react";

export default class ErrorBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) { return { error }; }
  componentDidCatch(error, info) { console.error("Page error:", error, info); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="panel"><div className="panel-body stack" style={{ justifyItems: "start" }}>
        <div className="msg msg-error"><AlertTriangle size={16} />This page hit an error: {this.state.error.message}</div>
        <div className="btn-row">
          <button className="btn btn-primary" onClick={() => this.setState({ error: null })}>Try again</button>
          <button className="btn" onClick={() => window.location.reload()}>Reload the app</button>
        </div>
      </div></div>
    );
  }
}
