import { FormEvent, useState } from "react";
import { api, type ScoreSessionResult } from "../api/client";

interface Props {
  onScored?: () => void;
}

const PRESETS = {
  payment_failure: {
    label: "Payment failure (high risk)",
    values: {
      time_on_page: 400,
      idle_time: 350,
      payment_failures: 3,
      cart_value: 320,
      viewed_shipping: false,
      cost_basis: 200,
    },
  },
  price_shopping: {
    label: "Price shopping",
    values: {
      time_on_page: 420,
      idle_time: 90,
      payment_failures: 0,
      cart_value: 280,
      viewed_shipping: false,
      cost_basis: 170,
    },
  },
  low_risk: {
    label: "Low risk browse",
    values: {
      time_on_page: 90,
      idle_time: 15,
      payment_failures: 0,
      cart_value: 55,
      viewed_shipping: true,
      cost_basis: 35,
    },
  },
} as const;

interface FormState {
  time_on_page: number;
  idle_time: number;
  payment_failures: number;
  cart_value: number;
  viewed_shipping: boolean;
  cost_basis: number;
}

export default function SessionSimulator({ onScored }: Props) {
  const [sessionId, setSessionId] = useState(() => `sess-${Date.now()}`);
  const [form, setForm] = useState<FormState>({ ...PRESETS.payment_failure.values });
  const [email, setEmail] = useState("shopper@example.com");
  const [phone, setPhone] = useState("+15551234567");
  const [holdout, setHoldout] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ScoreSessionResult | null>(null);

  const applyPreset = (key: keyof typeof PRESETS) => {
    setForm({ ...PRESETS[key].values });
    setSessionId(`sess-${Date.now()}`);
    setResult(null);
    setError(null);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const response = await api.scoreSession({
        session_id: sessionId,
        ...form,
        email,
        phone,
        is_holdout_control: holdout,
      });
      setResult(response);
      onScored?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scoring failed");
    } finally {
      setLoading(false);
    }
  };

  const riskBadge = result
    ? result.risk_score > 0.65
      ? "danger"
      : result.risk_score > 0.35
        ? "warning"
        : "success"
    : null;

  return (
    <section aria-labelledby="simulator-heading">
      <h2 id="simulator-heading">Session Simulator</h2>
      <p style={{ color: "var(--text-muted)", marginTop: 0, marginBottom: "1rem" }}>
        Submit clickstream features to score abandonment risk and trigger rescue actions.
      </p>

      <div className="presets">
        {Object.entries(PRESETS).map(([key, preset]) => (
          <button
            key={key}
            type="button"
            className="secondary"
            onClick={() => applyPreset(key as keyof typeof PRESETS)}
          >
            {preset.label}
          </button>
        ))}
      </div>

      <form onSubmit={(e) => void handleSubmit(e)} className="card">
        <div className="form-row">
          <div>
            <label htmlFor="session_id">Session ID</label>
            <input id="session_id" value={sessionId} onChange={(e) => setSessionId(e.target.value)} required />
          </div>
          <div>
            <label htmlFor="email">Email</label>
            <input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div>
            <label htmlFor="phone">Phone</label>
            <input id="phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
          </div>
        </div>

        <div className="form-row">
          {(["time_on_page", "idle_time", "payment_failures", "cart_value", "cost_basis"] as const).map((field) => (
            <div key={field}>
              <label htmlFor={field}>{field.replaceAll("_", " ")}</label>
              <input
                id={field}
                type="number"
                min={0}
                step={field.includes("time") || field.includes("value") || field === "cost_basis" ? "any" : 1}
                value={form[field]}
                onChange={(e) => {
                  const raw = e.target.value;
                  if (raw === "" || raw === "-") {
                    return;
                  }
                  const parsed = field === "payment_failures" ? Number.parseInt(raw, 10) : Number.parseFloat(raw);
                  if (!Number.isNaN(parsed) && parsed >= 0) {
                    setForm((prev) => ({ ...prev, [field]: parsed }));
                  }
                }}
                required
              />
            </div>
          ))}
        </div>

        <div className="checkbox-row">
          <input
            id="viewed_shipping"
            type="checkbox"
            checked={form.viewed_shipping}
            onChange={(e) => setForm((prev) => ({ ...prev, viewed_shipping: e.target.checked }))}
          />
          <label htmlFor="viewed_shipping">Viewed shipping page</label>
        </div>

        <div className="checkbox-row">
          <input id="holdout" type="checkbox" checked={holdout} onChange={(e) => setHoldout(e.target.checked)} />
          <label htmlFor="holdout">Holdout control (no intervention)</label>
        </div>

        <button type="submit" disabled={loading}>
          {loading ? (
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="spinner" style={{ width: 16, height: 16, borderWidth: 2 }} />
              Scoring…
            </span>
          ) : (
            "Score Session"
          )}
        </button>

        {error && (
          <div className="error" role="alert">
            <span className="status-dot" style={{ background: "var(--danger)" }} />
            {error}
          </div>
        )}

        {result && (
          <div className="result" aria-live="polite">
            <p style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
              Risk score:{" "}
              <span className={`badge ${riskBadge ?? ""}`}>{(result.risk_score * 100).toFixed(1)}%</span>
            </p>
            <p>Rescue triggered: <strong>{result.rescue_triggered ? "Yes" : "No"}</strong></p>
            {result.diagnosis && <p>Diagnosis: <strong>{result.diagnosis}</strong></p>}
            <p>Action: <strong>{result.action}</strong></p>
            <p>Latency: {result.decision_latency_ms.toFixed(1)} ms</p>
          </div>
        )}
      </form>
    </section>
  );
}
