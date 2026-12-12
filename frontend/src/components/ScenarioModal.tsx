interface Props {
  open: boolean;
  error?: string;
  onClose: () => void;
  onSelectScenario: (scenario: string) => void;
  loading: boolean;
}

const SCENARIOS = [
  { key: "payment_failure", icon: "💳", label: "Payment Failure", desc: "Customer's payment failed at checkout" },
  { key: "high_shipping", icon: "🚚", label: "High Shipping Cost", desc: "Customer saw shipping fees and hesitated" },
  { key: "price_shopping", icon: "🔍", label: "Price Shopping", desc: "Customer is comparing prices elsewhere" },
  { key: "idle_customer", icon: "😴", label: "Idle Customer", desc: "Customer left the page inactive" },
  { key: "normal_checkout", icon: "✅", label: "Normal Checkout", desc: "Customer completes purchase normally" },
];

export default function ScenarioModal({ open, onClose, onSelectScenario, loading, error }: Props) {
  if (!open) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-labelledby="scenario-title">
        <div className="modal-header">
          <h3 id="scenario-title">Choose a Checkout Scenario</h3>
          <p className="modal-desc">Select how the customer behaves at checkout to see AI intervention in action.</p>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {error && <p role="alert">{error}</p>}
        <div className="scenario-list">
          {SCENARIOS.map((scenario) => (
            <button
              key={scenario.key}
              type="button"
              className="scenario-option"
              onClick={() => onSelectScenario(scenario.key)}
              disabled={loading}
            >
              <span className="scenario-option-icon">{scenario.icon}</span>
              <span className="scenario-option-content">
                <span className="scenario-option-label">{scenario.label}</span>
                <span className="scenario-option-desc">{scenario.desc}</span>
              </span>
              <span className="scenario-option-arrow">→</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
