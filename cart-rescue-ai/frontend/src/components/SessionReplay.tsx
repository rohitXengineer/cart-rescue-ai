import { useEffect, useState } from "react";
import { api } from "../api/client";

interface Props {
  sessionId: string;
  onClose: () => void;
}

export default function SessionReplay({ sessionId, onClose }: Props) {
  const [timeline, setTimeline] = useState<Awaited<ReturnType<typeof api.getSessionTimeline>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api.getSessionTimeline(sessionId)
      .then((data) => {
        if (!cancelled) {
          setTimeline(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load session");
          setLoading(false);
        }
      });
    return () => { cancelled = true; };
  }, [sessionId]);

  const getStepIcon = (type?: string) => {
    switch (type) {
      case "ai": return "🤖";
      case "customer": return "👤";
      case "outcome": return "✅";
      default: return "📌";
    }
  };

  const getStepColor = (type?: string) => {
    switch (type) {
      case "ai": return "var(--primary-soft)";
      case "customer": return "var(--surface-muted)";
      case "outcome": return "var(--success-soft)";
      default: return "var(--surface)";
    }
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="replay-modal" onClick={(e) => e.stopPropagation()}>
        <div className="replay-header">
          <div>
            <h3>Session Replay</h3>
            <p className="replay-subtitle">{sessionId}</p>
          </div>
          <button type="button" className="modal-close" onClick={onClose}>×</button>
        </div>

        {loading && (
          <div className="replay-loading">
            <div className="ai-processing-spinner" />
            <p>Loading session timeline...</p>
          </div>
        )}

        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}

        {timeline && (
          <>
            <div className="replay-summary">
              <div className="replay-metric">
                <span className="replay-metric-label">Risk Score</span>
                <span className={`replay-metric-value ${timeline.risk_score > 0.65 ? "high" : "low"}`}>
                  {(timeline.risk_score * 100).toFixed(0)}%
                </span>
              </div>
              <div className="replay-metric">
                <span className="replay-metric-label">Confidence</span>
                <span className="replay-metric-value">
                  {(timeline.confidence_score * 100).toFixed(0)}%
                </span>
              </div>
              <div className="replay-metric">
                <span className="replay-metric-label">Diagnosis</span>
                <span className="replay-metric-value">{timeline.diagnosis}</span>
              </div>
              <div className="replay-metric">
                <span className="replay-metric-label">Action</span>
                <span className="replay-metric-value">{timeline.selected_action}</span>
              </div>
              <div className="replay-metric">
                <span className="replay-metric-label">Outcome</span>
                <span className={`replay-metric-value ${timeline.converted ? "success" : "danger"}`}>
                  {timeline.converted ? "Recovered" : "Abandoned"}
                </span>
              </div>
            </div>

            <div className="replay-timeline">
              {timeline.session_timeline.map((event, idx) => (
                <div key={idx} className="replay-step" style={{ borderLeftColor: getStepColor(event.type) }}>
                  <div className="replay-step-marker">
                    {getStepIcon(event.type)}
                  </div>
                  <div className="replay-step-content">
                    <div className="replay-step-time">{event.time}</div>
                    <div className="replay-step-title">{event.step}</div>
                    {event.detail && <div className="replay-step-detail">{event.detail}</div>}
                  </div>
                </div>
              ))}
            </div>

            {timeline.top_features && Object.keys(timeline.top_features).length > 0 && (
              <div className="replay-features">
                <h4>Top Contributing Factors</h4>
                <div className="replay-features-list">
                  {Object.entries(timeline.top_features)
                    .sort((a, b) => (b[1].importance || 0) - (a[1].importance || 0))
                    .slice(0, 5)
                    .map(([key, val]) => (
                      <div key={key} className="replay-feature-item">
                        <span className="replay-feature-name">{key.replace(/_/g, " ")}</span>
                        <div className="replay-feature-bar">
                          <div className="replay-feature-fill" style={{ width: `${Math.min(100, (val.importance || 0) * 100)}%` }} />
                        </div>
                        <span className="replay-feature-value">{typeof val.value === "number" ? val.value.toFixed(2) : String(val.value)}</span>
                      </div>
                    ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
