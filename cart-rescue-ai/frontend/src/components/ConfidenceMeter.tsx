interface ConfidenceMeterProps {
  riskScore: number;
  confidenceScore: number;
}

export default function ConfidenceMeter({ riskScore, confidenceScore }: ConfidenceMeterProps) {
  const riskPercent = Math.round(riskScore * 100);
  const confidencePercent = Math.round(confidenceScore * 100);

  return (
    <div className="confidence-meter">
      <div className="confidence-section">
        <div className="confidence-label">
          <span>Risk Score</span>
          <span className="confidence-value">{riskPercent}%</span>
        </div>
        <div className="confidence-bar-track">
          <div className="confidence-bar-fill risk" style={{ width: `${riskPercent}%` }} />
        </div>
      </div>

      <div className="confidence-section">
        <div className="confidence-label">
          <span>Confidence</span>
          <span className="confidence-value">{confidencePercent}%</span>
        </div>
        <div className="confidence-bar-track">
          <div className="confidence-bar-fill confidence" style={{ width: `${confidencePercent}%` }} />
        </div>
      </div>
    </div>
  );
}
