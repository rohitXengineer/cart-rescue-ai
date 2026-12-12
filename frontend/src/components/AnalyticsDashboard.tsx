import { useCallback, useEffect, useState } from "react";
import { api, type Analytics, type Dashboard } from "../api/client";

function formatCurrency(value: number): string {
  return new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" }).format(value);
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

interface Props {
  refreshTrigger?: number;
}

export default function AnalyticsDashboard({ refreshTrigger }: Props) {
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
      <section aria-labelledby="analytics-heading">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
          <h2 id="analytics-heading" style={{ margin: 0 }}>Programme Analytics</h2>
        </div>
        <div className="grid">
          {Array.from({ length: 6 }).map((_, i) => (
            <article key={i} className="card" style={{ opacity: 0.6 }}>
              <div className="metric-label">Loading…</div>
              <div className="metric-value" style={{ width: "60%", height: "2rem", background: "var(--border-light)", borderRadius: "var(--radius-sm)", animation: "pulse 1.5s infinite" }} />
            </article>
          ))}
        </div>
      </section>
    );
  }

  if (error) {
    return (
      <section aria-labelledby="analytics-heading">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
          <h2 id="analytics-heading" style={{ margin: 0 }}>Programme Analytics</h2>
        </div>
        <div className="error" role="alert">
          <span className="status-dot" style={{ background: "var(--danger)" }} />
          {error}
          <div style={{ marginTop: "0.75rem" }}>
            <button type="button" onClick={() => void load()}>Retry</button>
          </div>
        </div>
      </section>
    );
  }

  if (!analytics || !dashboard) {
    return null;
  }

  return (
    <section aria-labelledby="analytics-heading">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
        <h2 id="analytics-heading" style={{ margin: 0 }}>Programme Analytics</h2>
        <button type="button" className="secondary" onClick={() => void load()} aria-label="Refresh analytics">
          Refresh
        </button>
      </div>

      <div className="grid">
        <article className="card">
          <div className="metric-label">Total Sessions</div>
          <div className="metric-value">{analytics.total_sessions.toLocaleString()}</div>
        </article>
        <article className="card">
          <div className="metric-label">Recovered Carts</div>
          <div className="metric-value">{analytics.recovered_carts.toLocaleString()}</div>
        </article>
        <article className="card">
          <div className="metric-label">Recovered Revenue</div>
          <div className="metric-value">{formatCurrency(analytics.recovered_revenue)}</div>
        </article>
        <article className="card">
          <div className="metric-label">Saved Margin</div>
          <div className="metric-value">{formatCurrency(analytics.saved_margin)}</div>
        </article>
        <article className="card">
          <div className="metric-label">Holdout Margin Lift</div>
          <div className="metric-value">{formatCurrency(analytics.holdout_margin_lift)}</div>
        </article>
        <article className="card">
          <div className="metric-label">Avg Decision Latency</div>
          <div className="metric-value">{analytics.average_latency.toFixed(1)} ms</div>
        </article>
      </div>

      <div className="two-col panel">
        <article className="card">
          <h3>Action Breakdown</h3>
          <ul className="breakdown-list">
            {Object.entries(dashboard.action_breakdown).map(([action, count]) => (
              <li key={action}>
                <span>{action}</span>
                <strong>{count}</strong>
              </li>
            ))}
            {Object.keys(dashboard.action_breakdown).length === 0 && (
              <li><span>No data yet</span></li>
            )}
          </ul>
        </article>
        <article className="card">
          <h3>Diagnosis Breakdown</h3>
          <ul className="breakdown-list">
            {Object.entries(dashboard.diagnosis_breakdown).map(([diagnosis, count]) => (
              <li key={diagnosis}>
                <span>{diagnosis}</span>
                <strong>{count}</strong>
              </li>
            ))}
            {Object.keys(dashboard.diagnosis_breakdown).length === 0 && (
              <li><span>No data yet</span></li>
            )}
          </ul>
        </article>
      </div>

      <div className="grid panel">
        <article className="card">
          <div className="metric-label">Conversion Rate</div>
          <div className="metric-value">{formatPercent(dashboard.conversion_rate)}</div>
        </article>
        <article className="card">
          <div className="metric-label">Treatment Conversion</div>
          <div className="metric-value">{formatPercent(dashboard.treatment_conversion_rate)}</div>
        </article>
        <article className="card">
          <div className="metric-label">Control Conversion</div>
          <div className="metric-value">{formatPercent(dashboard.control_conversion_rate)}</div>
        </article>
      </div>
    </section>
  );
}
