import { useCallback, useEffect, useRef, useState } from "react";
import { api, DIAGNOSIS_LABELS, ACTION_LABELS, type ActiveSession, type Analytics, type AuditSession } from "../api/client";
import BusinessImpactSimulator from "./BusinessImpactSimulator";
import SessionReplay from "./SessionReplay";
import ConfidenceMeter from "./ConfidenceMeter";

function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);
}

function formatMs(value: number): string {
  return `${value.toFixed(1)} ms`;
}

function truncateSessionId(sessionId: string): string {
  if (sessionId.length <= 12) return sessionId;
  return `${sessionId.slice(0, 12)}…`;
}

function timeAgo(timestamp: number): string {
  const diff = Date.now() - timestamp * 1000;
  const seconds = Math.floor(diff / 1000);
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ago`;
}

function getSessionStatus(session: AuditSession): string {
  if (session.converted && session.selected_action === "DO_NOTHING") return "checked_out";
  if (session.converted && session.selected_action !== "DO_NOTHING") return "recovered";
  if (!session.converted && session.selected_action !== "DO_NOTHING") return "at_risk";
  return "completed";
}

function getCustomerResponse(session: AuditSession): string {
  if (session.selected_action === "DO_NOTHING") return "No Intervention";
  if (session.converted) return "Accepted";
  return "Ignored";
}

function getActiveSessionStep(session: ActiveSession): string {
  if (session.payment_failures > 0) return "Payment Failed";
  if (session.viewed_shipping) return "Viewing Shipping";
  if (session.cart_value > 0) return "Checkout";
  return "Browsing";
}

function getNotificationType(action: string): string {
  switch (action) {
    case "UPI_RETRY_DRAWER":
      return "Retry Payment Popup";
    case "EXPRESS_DELIVERY_WAIVER":
      return "Free Shipping Offer";
    case "TARGETED_DISCOUNT":
      return "Discount Code Sent";
    default:
      return "None";
  }
}

interface Props {
  refreshTrigger?: number;
}

export default function AdminDashboard({ refreshTrigger }: Props) {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [auditLog, setAuditLog] = useState<AuditSession[]>([]);
  const [activeSessions, setActiveSessions] = useState<ActiveSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [replaySessionId, setReplaySessionId] = useState<string | null>(null);
  const [businessInsights, setBusinessInsights] = useState<Awaited<ReturnType<typeof api.getBusinessInsights>> | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [a, audit, active, insights] = await Promise.all([
        api.getAnalytics(),
        api.getAuditLog(50),
        api.getActiveSessions(),
        api.getBusinessInsights().catch(() => null),
      ]);
      setAnalytics(a);
      setAuditLog(audit.sessions);
      setActiveSessions(active.sessions);
      if (insights) setBusinessInsights(insights);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    intervalRef.current = setInterval(() => {
      void load();
    }, 4000);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [load, refreshTrigger]);

  const totalSessions = (analytics?.total_sessions ?? 0) + activeSessions.length;
  const highRiskCount = auditLog.filter((s) => s.risk_score > 0.65).length;
  const recoveredCount = auditLog.filter((s) => s.converted && s.selected_action !== "DO_NOTHING").length;
  const abandonedCount = auditLog.filter((s) => !s.converted && s.selected_action !== "DO_NOTHING").length;
  const recoveryRate = recoveredCount + abandonedCount > 0 ? (recoveredCount / (recoveredCount + abandonedCount)) * 100 : 0;

  const topDiagnoses = Object.entries(
    auditLog.reduce<Record<string, number>>((acc, s) => {
      const key = s.diagnosis || "General Hesitation";
      acc[key] = (acc[key] || 0) + 1;
      return acc;
    }, {})
  )
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5);

  const actionSuccessCounts: Record<string, { total: number; recovered: number }> = {};
  auditLog.forEach((s) => {
    const key = s.selected_action || "do_nothing";
    if (!actionSuccessCounts[key]) actionSuccessCounts[key] = { total: 0, recovered: 0 };
    actionSuccessCounts[key].total += 1;
    if (s.converted && s.selected_action !== "DO_NOTHING") {
      actionSuccessCounts[key].recovered += 1;
    }
  });

  const acceptedCount = auditLog.filter((s) => s.converted && s.selected_action !== "DO_NOTHING").length;
  const ignoredCount = auditLog.filter((s) => !s.converted && s.selected_action !== "DO_NOTHING").length;
  const noInterventionCount = auditLog.filter((s) => s.selected_action === "DO_NOTHING").length;

  const handleSessionClick = (session: AuditSession) => {
    setReplaySessionId(session.session_id);
  };

  const handleActiveSessionClick = (session: ActiveSession) => {
    setReplaySessionId(session.session_id);
  };

  if (loading && auditLog.length === 0 && activeSessions.length === 0) {
    return (
      <div className="admin-dashboard">
        <div className="admin-header">
          <h2>Admin Dashboard</h2>
          <span className="auto-refresh">auto-refreshing every 4s</span>
        </div>
        <div className="admin-grid">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="admin-card" style={{ opacity: 0.6 }}>
              <div className="admin-label">Loading…</div>
              <div className="admin-value" style={{ width: "60%", height: "2rem", background: "var(--border-light)", borderRadius: "var(--radius-sm)", animation: "pulse 1.5s infinite" }} />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="admin-dashboard">
        <div className="admin-header">
          <h2>Admin Dashboard</h2>
          <span className="auto-refresh">auto-refreshing every 4s</span>
        </div>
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

  return (
    <div className="admin-dashboard">
      <div className="admin-header">
        <h2>Admin Dashboard</h2>
        <span className="auto-refresh">auto-refreshing every 4s</span>
      </div>

      {/* 7. Business Impact - Top KPI Cards */}
      <div className="admin-section">
        <h3>Business Impact</h3>
        <div className="admin-kpi-grid">
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Total Sessions</div>
            <div className="admin-kpi-value">{totalSessions}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Active Now</div>
            <div className="admin-kpi-value">{activeSessions.length}</div>
          </div>
          <div className="admin-kpi-card admin-kpi--danger">
            <div className="admin-kpi-label">High Risk</div>
            <div className="admin-kpi-value">{highRiskCount}</div>
          </div>
          <div className="admin-kpi-card admin-kpi--success">
            <div className="admin-kpi-label">Recovered Orders</div>
            <div className="admin-kpi-value">{recoveredCount}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Abandoned Orders</div>
            <div className="admin-kpi-value">{abandonedCount}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Recovery Rate</div>
            <div className="admin-kpi-value">{recoveryRate.toFixed(1)}%</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Revenue Recovered</div>
            <div className="admin-kpi-value">{formatCurrency(analytics?.recovered_revenue ?? 0)}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Margin Saved</div>
            <div className="admin-kpi-value">{formatCurrency(analytics?.saved_margin ?? 0)}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Avg AI Decision Time</div>
            <div className="admin-kpi-value">{formatMs(analytics?.average_latency ?? 0)}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Self-Check Pass Rate</div>
            <div className="admin-kpi-value">{((analytics?.self_check_pass_rate ?? 1) * 100).toFixed(1)}%</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Consent Compliance</div>
            <div className="admin-kpi-value">{((analytics?.consent_compliance_rate ?? 1) * 100).toFixed(1)}%</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Incremental Margin Saved</div>
            <div className="admin-kpi-value">{formatCurrency(analytics?.incremental_margin_saved ?? 0)}</div>
          </div>
          <div className="admin-kpi-card">
            <div className="admin-kpi-label">Avg Discount per Recovery</div>
            <div className="admin-kpi-value">{formatCurrency(analytics?.avg_discount_per_recovery ?? 0)}</div>
          </div>
        </div>
      </div>

      {/* Business Impact Simulator */}
      <div className="admin-section">
        <BusinessImpactSimulator
          recoveredRevenue={analytics?.recovered_revenue ?? 0}
          recoveredOrders={recoveredCount}
          totalSessions={totalSessions}
          avgOrderValue={analytics?.recovered_revenue && recoveredCount > 0 ? analytics.recovered_revenue / recoveredCount : 2500}
        />
      </div>

      {/* Merchant Insights */}
      {businessInsights && businessInsights.insights.length > 0 && (
        <div className="admin-section">
          <h3>Merchant Insights</h3>
          <p className="admin-desc">AI-generated actionable insights from recent session data.</p>
          <div className="insights-grid">
            {businessInsights.insights.map((insight, idx) => (
              <div key={idx} className={`insight-card insight-${insight.severity}`}>
                <div className="insight-icon">
                  {insight.severity === "success" && "✅"}
                  {insight.severity === "high" && "⚠️"}
                  {insight.severity === "medium" && "ℹ️"}
                </div>
                <div className="insight-content">
                  <h4>{insight.title}</h4>
                  <p>{insight.description}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 1. Live Customer Sessions */}
      <div className="admin-section">
        <h3>Live Customer Sessions</h3>
        <p className="admin-desc">Real-time view of all customer sessions being monitored by AI.</p>
        <div className="table-wrap">
          <table className="admin-table admin-table--live">
            <thead>
              <tr>
                <th>Session</th>
                <th>Status</th>
                <th>Current Step</th>
                <th>Risk</th>
                <th>Cart Value</th>
              </tr>
            </thead>
            <tbody>
              {activeSessions.length === 0 && auditLog.length === 0 ? (
                <tr>
                  <td colSpan={5} className="admin-empty-cell">No sessions yet</td>
                </tr>
              ) : (
                <>
                  {activeSessions.map((session) => (
                    <tr key={`active-${session.session_id}`} style={{ cursor: "pointer" }} onClick={() => handleActiveSessionClick(session)}>
                      <td className="cell-session">{truncateSessionId(session.session_id)}</td>
                      <td>
                        <span className="status-badge active">Active</span>
                      </td>
                      <td>{getActiveSessionStep(session)}</td>
                      <td>—</td>
                      <td>{formatCurrency(session.cart_value)}</td>
                    </tr>
                  ))}
                  {auditLog.map((session) => {
                    const status = getSessionStatus(session);
                    return (
                      <tr key={`audit-${session.session_id}`} className={session.risk_score > 0.65 ? "row-risk" : ""} style={{ cursor: "pointer" }} onClick={() => handleSessionClick(session)}>
                        <td className="cell-session">{truncateSessionId(session.session_id)}</td>
                        <td>
                          <span className={`status-badge ${status}`}>{status.replace("_", " ")}</span>
                        </td>
                        <td>{status === "recovered" || status === "checked_out" ? "Order Completed" : status === "at_risk" ? "Abandoned" : "Completed"}</td>
                        <td>{session.risk_score > 0 ? `${(session.risk_score * 100).toFixed(0)}%` : "—"}</td>
                        <td>{formatCurrency(session.cart_value)}</td>
                      </tr>
                    );
                  })}
                </>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 2. AI Prediction Results */}
      <div className="admin-section">
        <h3>AI Prediction Results</h3>
        <p className="admin-desc">What the AI predicted for completed sessions.</p>
        <div className="admin-prediction-grid">
          {auditLog.length === 0 ? (
            <div className="admin-empty">No predictions yet</div>
          ) : (
            auditLog.map((session) => (
              <div key={session.session_id} className="prediction-card" onClick={() => setReplaySessionId(session.session_id)} style={{ cursor: "pointer" }}>
                <div className="prediction-header">
                  <span className="cell-session">{truncateSessionId(session.session_id)}</span>
                  <span className={`risk-badge ${session.risk_score > 0.65 ? "high" : "low"}`}>
                    {session.risk_score > 0 ? `${(session.risk_score * 100).toFixed(0)}%` : "—"}
                  </span>
                </div>
                <div className="prediction-body">
                  <ConfidenceMeter riskScore={session.risk_score} confidenceScore={session.confidence_score ?? 0.5} />
                </div>
                <div className="prediction-footer">
                  <span>{DIAGNOSIS_LABELS[session.diagnosis] || session.diagnosis || "—"}</span>
                  <span className="cell-latency">{formatMs(session.decision_latency_ms)}</span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* 4. AI Decisions */}
      <div className="admin-section">
        <h3>AI Decisions</h3>
        <p className="admin-desc">Actions taken by the AI for completed sessions.</p>
        <div className="table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Session</th>
                <th>AI Action</th>
                <th>Reason</th>
              </tr>
            </thead>
            <tbody>
              {auditLog.length === 0 ? (
                <tr>
                  <td colSpan={3} className="admin-empty-cell">No decisions yet</td>
                </tr>
              ) : (
                auditLog.map((session) => (
                  <tr key={session.session_id}>
                    <td className="cell-session">{truncateSessionId(session.session_id)}</td>
                    <td>{ACTION_LABELS[session.selected_action] || session.selected_action || "—"}</td>
                    <td>{DIAGNOSIS_LABELS[session.diagnosis] || session.diagnosis || "—"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 5. Customer Outcomes */}
      <div className="admin-section">
        <h3>Customer Outcomes</h3>
        <p className="admin-desc">How customers responded to AI interventions.</p>
        <div className="admin-outcomes-grid">
          <div className="admin-outcome-card">
            <div className="admin-outcome-label">Accepted</div>
            <div className="admin-outcome-value admin-outcome--accepted">{acceptedCount}</div>
          </div>
          <div className="admin-outcome-card">
            <div className="admin-outcome-label">Ignored</div>
            <div className="admin-outcome-value admin-outcome--ignored">{ignoredCount}</div>
          </div>
          <div className="admin-outcome-card">
            <div className="admin-outcome-label">No Intervention</div>
            <div className="admin-outcome-value">{noInterventionCount}</div>
          </div>
        </div>
        <div className="table-wrap" style={{ marginTop: "1rem" }}>
          <table className="admin-table">
            <thead>
              <tr>
                <th>Session</th>
                <th>Response</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {auditLog.length === 0 ? (
                <tr>
                  <td colSpan={3} className="admin-empty-cell">No outcomes yet</td>
                </tr>
              ) : (
                auditLog.map((session) => {
                  const response = getCustomerResponse(session);
                  const status = getSessionStatus(session);
                  return (
                    <tr key={session.session_id}>
                      <td className="cell-session">{truncateSessionId(session.session_id)}</td>
                      <td>{response}</td>
                      <td>
                        <span className={`status-badge ${status}`}>
                          {status === "recovered" ? "Order Completed" : status === "checked_out" ? "Order Completed" : status === "at_risk" ? "Abandoned" : "Completed"}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 8. AI Performance */}
      <div className="admin-section">
        <h3>AI Performance</h3>
        <p className="admin-desc">Which abandonment reasons are most common and which interventions work best.</p>
        <div className="admin-breakdowns">
          <div className="admin-breakdown-card">
            <h4>Top Abandonment Reasons</h4>
            {topDiagnoses.length === 0 ? (
              <p className="admin-empty">No data yet</p>
            ) : (
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Reason</th>
                    <th>Count</th>
                    <th>Share</th>
                  </tr>
                </thead>
                <tbody>
                  {topDiagnoses.map(([reason, count]) => {
                    const total = auditLog.length;
                    const share = total > 0 ? ((count / total) * 100).toFixed(1) : "0.0";
                    return (
                      <tr key={reason}>
                        <td>{DIAGNOSIS_LABELS[reason] || reason}</td>
                        <td>{count}</td>
                        <td>{share}%</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
          <div className="admin-breakdown-card">
            <h4>Most Successful AI Interventions</h4>
            {Object.keys(actionSuccessCounts).length === 0 ? (
              <p className="admin-empty">No interventions yet</p>
            ) : (
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Action</th>
                    <th>Count</th>
                    <th>Recovered</th>
                    <th>Success Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(actionSuccessCounts)
                    .sort((a, b) => b[1].recovered - a[1].recovered)
                    .map(([action, data]) => {
                      const successRate = data.total > 0 ? ((data.recovered / data.total) * 100).toFixed(1) : "0.0";
                      return (
                        <tr key={action}>
                          <td>{ACTION_LABELS[action] || action}</td>
                          <td>{data.total}</td>
                          <td>{data.recovered}</td>
                          <td>{successRate}%</td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>

      {/* 10. Notifications Log */}
      <div className="admin-section">
        <h3>Notifications Log</h3>
        <p className="admin-desc">AI interventions sent to customers.</p>
        <div className="table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Session</th>
                <th>Notification Type</th>
                <th>Sent At</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {auditLog.length === 0 ? (
                <tr>
                  <td colSpan={4} className="admin-empty-cell">No notifications yet</td>
                </tr>
              ) : (
                auditLog
                  .filter((s) => s.selected_action !== "DO_NOTHING")
                  .map((session) => {
                    const status = session.converted ? "Delivered" : "Pending";
                    return (
                      <tr key={session.session_id}>
                        <td className="cell-session">{truncateSessionId(session.session_id)}</td>
                        <td>{getNotificationType(session.selected_action)}</td>
                        <td>{timeAgo(new Date(session.timestamp).getTime() / 1000)}</td>
                        <td>
                          <span className={`status-badge ${session.converted ? "recovered" : "at_risk"}`}>{status}</span>
                        </td>
                      </tr>
                    );
                  })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 9. Session Replay Modal */}
      {replaySessionId && (
        <SessionReplay
          sessionId={replaySessionId}
          onClose={() => setReplaySessionId(null)}
        />
      )}
    </div>
  );
}
