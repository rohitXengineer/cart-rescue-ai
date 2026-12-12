import { FormEvent, useState } from "react";
import { api } from "../api/client";

interface Props {
  onUpdated?: () => void;
}

export default function ConversionForm({ onUpdated }: Props) {
  const [sessionId, setSessionId] = useState("");
  const [converted, setConverted] = useState(true);
  const [marginImpact, setMarginImpact] = useState(25);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const result = await api.recordConversion({
        session_id: sessionId,
        converted,
        margin_impact: marginImpact,
      });
      setMessage(`Updated ${result.session_id}: converted=${result.converted}`);
      onUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section aria-labelledby="conversion-heading">
      <h2 id="conversion-heading">Record Conversion</h2>
      <p style={{ color: "var(--text-muted)", marginTop: 0, marginBottom: "1rem" }}>
        Mark a previously scored session as converted to update revenue metrics.
      </p>

      <form onSubmit={(e) => void handleSubmit(e)} className="card">
        <div className="form-row">
          <div>
            <label htmlFor="conv_session_id">Session ID</label>
            <input
              id="conv_session_id"
              value={sessionId}
              onChange={(e) => setSessionId(e.target.value)}
              required
              placeholder="sess-..."
            />
          </div>
          <div>
            <label htmlFor="margin_impact">Margin impact ($)</label>
            <input
              id="margin_impact"
              type="number"
              step="any"
              value={marginImpact}
              onChange={(e) => {
                const raw = e.target.value;
                if (raw === "" || raw === "-") {
                  return;
                }
                const parsed = Number.parseFloat(raw);
                if (!Number.isNaN(parsed)) {
                  setMarginImpact(parsed);
                }
              }}
            />
          </div>
        </div>

        <div className="checkbox-row">
          <input
            id="converted"
            type="checkbox"
            checked={converted}
            onChange={(e) => setConverted(e.target.checked)}
          />
          <label htmlFor="converted">Converted</label>
        </div>

        <button type="submit" disabled={loading || !sessionId.trim()}>
          {loading ? (
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
              <span className="spinner" style={{ width: 16, height: 16, borderWidth: 2 }} />
              Saving…
            </span>
          ) : (
            "Update Conversion"
          )}
        </button>

        {message && (
          <div className="result" role="status" style={{ marginTop: "1rem" }}>
            {message}
          </div>
        )}
        {error && (
          <div className="error" role="alert">
            <span className="status-dot" style={{ background: "var(--danger)" }} />
            {error}
          </div>
        )}
      </form>
    </section>
  );
}
