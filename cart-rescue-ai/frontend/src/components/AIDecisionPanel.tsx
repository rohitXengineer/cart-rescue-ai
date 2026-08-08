import { useState } from "react";
import { api, ACTION_LABELS, DIAGNOSIS_LABELS, type ScoreSessionResult } from "../api/client";

interface Props {
  result: ScoreSessionResult;
  onConversionRecorded: () => void;
}

export default function AIDecisionPanel({ result, onConversionRecorded }: Props) {
  const [converting, setConverting] = useState(false);
  const [conversionMessage, setConversionMessage] = useState<string | null>(null);

  const riskPercent = Math.round(result.risk_score * 100);
  const riskLevel = riskPercent > 65 ? "high" : riskPercent > 35 ? "medium" : "low";
  const riskLabel = riskLevel === "high" ? "High Abandonment Risk" : riskLevel === "medium" ? "Medium Risk" : "Low Risk";
  const diagnosisText = result.diagnosis ? DIAGNOSIS_LABELS[result.diagnosis] || result.diagnosis : "No risk detected";
  const actionText = ACTION_LABELS[result.action] || result.action;

  const handleSimulatePurchase = async () => {
    if (!result.rescue_triggered) return;
    setConverting(true);
    setConversionMessage(null);
    try {
      const marginImpact = result.rescue_triggered ? 2499 * 0.1 : 0;
      await api.recordConversion({
        session_id: result.session_id,
        converted: true,
        margin_impact: marginImpact,
      });
      setConversionMessage("Customer completed purchase! Revenue saved.");
      onConversionRecorded();
    } catch (err) {
      setConversionMessage("Failed to record conversion.");
    } finally {
      setConverting(false);
    }
  };

  return (
    <div className="ai-panel">
      <h3>AI Decision</h3>

      <div className="ai-grid">
        <div className="ai-card">
          <div className="ai-label">Risk Score</div>
          <div className="ai-value">
            <span className={`badge ${riskLevel}`}>{riskPercent}%</span>
          </div>
          <div className="ai-sublabel">{riskLabel}</div>
        </div>

        <div className="ai-card">
          <div className="ai-label">Diagnosis</div>
          <div className="ai-value">{diagnosisText}</div>
        </div>

        <div className="ai-card">
          <div className="ai-label">Recommended Action</div>
          <div className="ai-value">{actionText}</div>
        </div>

        <div className="ai-card">
          <div className="ai-label">Decision Time</div>
          <div className="ai-value">{result.decision_latency_ms.toFixed(1)} ms</div>
        </div>
      </div>

      {result.rescue_triggered && result.action !== "DO_NOTHING" && (
        <div className="simulate-purchase">
          <button type="button" onClick={handleSimulatePurchase} disabled={converting}>
            {converting ? "Processing…" : "Simulate Customer Completing Purchase"}
          </button>
          {conversionMessage && (
            <p className={`conversion-message ${conversionMessage.includes("Failed") ? "error" : "success"}`}>
              {conversionMessage}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
