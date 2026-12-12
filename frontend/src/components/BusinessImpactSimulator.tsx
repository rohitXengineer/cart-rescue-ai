interface BusinessImpactSimulatorProps {
  recoveredRevenue: number;
  recoveredOrders: number;
  totalSessions: number;
  avgOrderValue: number;
}

export default function BusinessImpactSimulator({
  recoveredRevenue,
  recoveredOrders,
  totalSessions,
  avgOrderValue,
}: BusinessImpactSimulatorProps) {
  const baselineRevenue = totalSessions * avgOrderValue;
  const aiRevenue = baselineRevenue + recoveredRevenue;

  return (
    <div className="impact-simulator">
      <h4>Business Impact Simulator</h4>
      <div className="impact-comparison">
        <div className="impact-side without-ai">
          <h5>Without AI</h5>
          <div className="impact-metric">
            <span className="impact-label">Projected Revenue</span>
            <span className="impact-value">₹{baselineRevenue.toLocaleString()}</span>
          </div>
          <div className="impact-metric">
            <span className="impact-label">Recovered Orders</span>
            <span className="impact-value">0</span>
          </div>
          <div className="impact-metric">
            <span className="impact-label">Revenue Lost</span>
            <span className="impact-value loss">₹{recoveredRevenue.toLocaleString()}</span>
          </div>
        </div>

        <div className="impact-divider">
          <span>VS</span>
        </div>

        <div className="impact-side with-ai">
          <h5>With AI</h5>
          <div className="impact-metric">
            <span className="impact-label">Projected Revenue</span>
            <span className="impact-value success">₹{aiRevenue.toLocaleString()}</span>
          </div>
          <div className="impact-metric">
            <span className="impact-label">Recovered Orders</span>
            <span className="impact-value success">{recoveredOrders}</span>
          </div>
          <div className="impact-metric">
            <span className="impact-label">Revenue Saved</span>
            <span className="impact-value success">₹{recoveredRevenue.toLocaleString()}</span>
          </div>
        </div>
      </div>

      <div className="impact-summary">
        <div className="impact-summary-item">
          <span className="impact-summary-label">Revenue Lift</span>
          <span className="impact-summary-value success">
            +₹{recoveredRevenue.toLocaleString()}
          </span>
        </div>
        <div className="impact-summary-item">
          <span className="impact-summary-label">Recovery Rate</span>
          <span className="impact-summary-value">
            {totalSessions > 0 ? ((recoveredOrders / totalSessions) * 100).toFixed(1) : "0.0"}%
          </span>
        </div>
      </div>
    </div>
  );
}
