import { useEffect, useState } from "react";
import { api } from "../api/client";

interface Props {
  sessionId: string;
}

export default function ExplainableAI({ sessionId }: Props) {
  const [data, setData] = useState<Awaited<ReturnType<typeof api.getSessionTimeline>> | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api.getSessionTimeline(sessionId)
      .then((d) => { if (!cancelled) { setData(d); setLoading(false); } })
      .catch(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [sessionId]);

  if (loading || !data) return null;

  const features = data.top_features || {};
  const entries = Object.entries(features)
    .sort((a, b) => (b[1].importance || 0) - (a[1].importance || 0))
    .slice(0, 5);

  return (
    <div className="explainable-ai">
      <h4>Why did the AI make this decision?</h4>
      <div className="explainable-reason">
        {data.diagnosis === "PAYMENT_FAILURE" && (
          <p>Payment failures are the strongest predictor of abandonment. The AI detected multiple failed payment attempts and recommended a UPI retry drawer to resolve the issue directly.</p>
        )}
        {data.diagnosis === "HIGH_SHIPPING" && (
          <p>The customer viewed shipping charges and showed hesitation. The AI recommended waiving express delivery fees to reduce friction and recover the order.</p>
        )}
        {data.diagnosis === "PRICE_SHOPPING" && (
          <p>The customer spent significant time on the page with a high-value cart but no payment attempts. The AI recommended a targeted discount to close the sale while preserving margin.</p>
        )}
        {data.diagnosis === "PASSIVE_BROWSING" && (
          <p>The customer showed low engagement signals. The AI determined no intervention was needed to avoid unnecessary discount spend.</p>
        )}
      </div>

      {entries.length > 0 && (
        <div className="explainable-features">
          <h5>Key Factors</h5>
          {entries.map(([key, val]) => (
            <div key={key} className="explainable-feature">
              <div className="explainable-feature-header">
                <span className="explainable-feature-name">{key.replace(/_/g, " ")}</span>
                <span className="explainable-feature-importance">
                  {((val.importance || 0) * 100).toFixed(0)}% impact
                </span>
              </div>
              <div className="explainable-feature-bar">
                <div
                  className="explainable-feature-fill"
                  style={{ width: `${Math.min(100, (val.importance || 0) * 100)}%` }}
                />
              </div>
              <div className="explainable-feature-value">
                Value: {typeof val.value === "number" ? val.value.toFixed(2) : String(val.value)}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="explainable-confidence">
        <span className="explainable-confidence-label">Prediction Confidence</span>
        <span className="explainable-confidence-value">{(data.confidence_score * 100).toFixed(0)}%</span>
      </div>
    </div>
  );
}
