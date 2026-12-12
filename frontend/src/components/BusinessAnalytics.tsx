import { useCallback, useEffect, useState } from "react";
import { api, DIAGNOSIS_LABELS, ACTION_LABELS, type Analytics, type Dashboard } from "../api/client";

function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

interface Props {
  refreshTrigger?: number;
}

export default function BusinessAnalytics({ refreshTrigger }: Props) {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [a, d] = await Promise.all([api.getAnalytics(), api.getDashboard()]);
      setAnalytics(a);
      setDashboard(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshTrigger]);

  if (loading) {
    return (
      <div className="business-section">
        <h3>Business Impact</h3>
        <div className="business-grid">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="business-card" style={{ opacity: 0.6 }}>
              <div className="business-label">Loading…</div>
              <div className="business-value" style={{ width: "60%", height: "2rem", background: "var(--border-light)", borderRadius: "var(--radius-sm)", animation: "pulse 1.5s infinite" }} />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="business-section">
        <h3>Business Impact</h3>
        <div className="error" role="alert">
          <span className="status-dot" style={{ background: "var(--danger)" }} />
          {error}
          <div style={{ marginTop: "0.75rem" }}>
            <button type="button" onClick={() => void load()}>Retry</button>
          </div>
        </div>
      </div>
    );
  }

  if (!analytics || !dashboard) {
    return null;
  }

  return (
    <div className="business-section">
      <h3>Business Impact</h3>
      <div className="business-grid">
        <div className="business-card">
          <div className="business-label">Recovered Revenue</div>
          <div className="business-value">{formatCurrency(analytics.recovered_revenue)}</div>
        </div>
        <div className="business-card">
          <div className="business-label">Recovered Customers</div>
          <div className="business-value">{analytics.recovered_carts.toLocaleString()}</div>
        </div>
        <div className="business-card">
          <div className="business-label">Conversion Rate</div>
          <div className="business-value">{formatPercent(dashboard.conversion_rate)}</div>
        </div>
        <div className="business-card">
          <div className="business-label">Margin Saved</div>
          <div className="business-value">{formatCurrency(analytics.saved_margin)}</div>
        </div>
        <div className="business-card">
          <div className="business-label">Avg Decision Time</div>
          <div className="business-value">{analytics.average_latency.toFixed(1)} ms</div>
        </div>
      </div>

      <div className="breakdowns">
        <div className="breakdown-card">
          <h4>Interventions</h4>
          <ul className="breakdown-list">
            {Object.entries(dashboard.action_breakdown).map(([action, count]) => (
              <li key={action}>
                <span>{ACTION_LABELS[action] || action}</span>
                <strong>{count}</strong>
              </li>
            ))}
            {Object.keys(dashboard.action_breakdown).length === 0 && (
              <li><span>No interventions yet</span></li>
            )}
          </ul>
        </div>
        <div className="breakdown-card">
          <h4>Abandonment Reasons</h4>
          <ul className="breakdown-list">
            {Object.entries(dashboard.diagnosis_breakdown).map(([diagnosis, count]) => (
              <li key={diagnosis}>
                <span>{DIAGNOSIS_LABELS[diagnosis] || diagnosis}</span>
                <strong>{count}</strong>
              </li>
            ))}
            {Object.keys(dashboard.diagnosis_breakdown).length === 0 && (
              <li><span>No data yet</span></li>
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}
