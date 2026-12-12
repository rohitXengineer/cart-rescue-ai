import { useState } from "react";
import { api, DIAGNOSIS_LABELS } from "../api/client";
import type { ScoreSessionResult } from "../api/client";

interface Props {
  result: ScoreSessionResult;
  onClose: () => void;
  onAction: (action: string) => void;
  onConversionRecorded: () => void;
}

export default function InterventionPopup({ result, onClose, onAction, onConversionRecorded }: Props) {
  const [step, setStep] = useState<"intervention" | "processing" | "success">("intervention");
  const [processingAction, setProcessingAction] = useState<string | null>(null);

  const diagnosisText = result.diagnosis ? DIAGNOSIS_LABELS[result.diagnosis] || result.diagnosis : "No issues detected";
  const riskPercent = Math.round(result.risk_score * 100);

  const handleIntervention = async (action: string) => {
    setProcessingAction(action);
    setStep("processing");
    onAction(action);

    await new Promise((resolve) => setTimeout(resolve, 1200));

    try {
      await api.recordConversion({
        session_id: result.session_id,
        converted: true,
        margin_impact: 2499 * 0.1,
      });
      onConversionRecorded();
    } catch {
      // ignore
    }

    setStep("success");
  };

  const handleClose = () => {
    setStep("intervention");
    setProcessingAction(null);
    onClose();
  };

  return (
    <div className="popup-overlay" onClick={handleClose}>
      <div className="popup" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        {step === "intervention" && (
          <>
            <div className="popup-icon">
              {result.diagnosis === "PAYMENT_FAILURE" && "💳"}
              {result.diagnosis === "HIGH_SHIPPING" && "🚚"}
              {result.diagnosis === "PRICE_SHOPPING" && "🏷️"}
              {result.diagnosis === "PASSIVE_BROWSING" && "👋"}
              {!result.diagnosis && "✅"}
            </div>
            <h3 className="popup-title">
              {result.diagnosis === "PAYMENT_FAILURE" && "Payment Failed"}
              {result.diagnosis === "HIGH_SHIPPING" && "Shipping Cost Too High"}
              {result.diagnosis === "PRICE_SHOPPING" && "Wait! Special Offer"}
              {result.diagnosis === "PASSIVE_BROWSING" && "Still There?"}
              {!result.diagnosis && "You're All Set!"}
            </h3>
            <p className="popup-message">
              {result.diagnosis === "PAYMENT_FAILURE" &&
                "Don't worry! We noticed your payment didn't go through. Your items are still in your cart."}
              {result.diagnosis === "HIGH_SHIPPING" &&
                "We understand shipping costs can be a concern. We'd like to offer you something special."}
              {result.diagnosis === "PRICE_SHOPPING" &&
                "We noticed you're comparing prices. Here's an exclusive offer just for you."}
              {result.diagnosis === "PASSIVE_BROWSING" &&
                "Looks like you stepped away. Would you like help completing your purchase?"}
              {!result.diagnosis && "Your checkout looks good. No action needed from you."}
            </p>

            <div className="popup-ai-reasoning">
              <div className="popup-reasoning-header">
                <span className="popup-reasoning-icon">🤖</span>
                <span>AI Reasoning</span>
              </div>
              <div className="popup-reasoning-body">
                <div className="popup-reasoning-row">
                  <span className="popup-reasoning-label">Risk Score</span>
                  <span className={`popup-reasoning-value ${riskPercent > 65 ? "high" : riskPercent > 35 ? "medium" : "low"}`}>
                    {riskPercent}%
                  </span>
                </div>
                <div className="popup-reasoning-row">
                  <span className="popup-reasoning-label">Diagnosis</span>
                  <span className="popup-reasoning-value">{diagnosisText}</span>
                </div>
                <div className="popup-reasoning-row">
                  <span className="popup-reasoning-label">Recommended Action</span>
                  <span className="popup-reasoning-value">
                    {result.action === "UPI_RETRY_DRAWER" && "Retry UPI Payment"}
                    {result.action === "EXPRESS_DELIVERY_WAIVER" && "Free Express Delivery"}
                    {result.action === "TARGETED_DISCOUNT" && "5% Discount Code"}
                    {result.action === "DO_NOTHING" && "No Intervention"}
                    {result.action === "CONTINUE_CHECKOUT" && "Continue Checkout"}
                  </span>
                </div>
                <div className="popup-reasoning-row">
                  <span className="popup-reasoning-label">Decision Time</span>
                  <span className="popup-reasoning-value">{result.decision_latency_ms.toFixed(1)} ms</span>
                </div>
              </div>
            </div>

            <div className="popup-actions">
              {result.diagnosis === "PAYMENT_FAILURE" && (
                <>
                  <button type="button" className="popup-btn primary" onClick={() => handleIntervention("UPI_RETRY_DRAWER")}>
                    Retry UPI Payment
                  </button>
                  <button type="button" className="popup-btn secondary" onClick={handleClose}>
                    Change Payment Method
                  </button>
                </>
              )}
              {result.diagnosis === "HIGH_SHIPPING" && (
                <>
                  <button type="button" className="popup-btn primary" onClick={() => handleIntervention("EXPRESS_DELIVERY_WAIVER")}>
                    Claim Free Express Delivery
                  </button>
                  <button type="button" className="popup-btn secondary" onClick={handleClose}>
                    Continue with Standard Shipping
                  </button>
                </>
              )}
              {result.diagnosis === "PRICE_SHOPPING" && (
                <>
                  <button type="button" className="popup-btn primary" onClick={() => handleIntervention("TARGETED_DISCOUNT")}>
                    Claim 5% Discount
                  </button>
                  <button type="button" className="popup-btn secondary" onClick={handleClose}>
                    Maybe Later
                  </button>
                </>
              )}
              {result.diagnosis === "PASSIVE_BROWSING" && (
                <>
                  <button type="button" className="popup-btn primary" onClick={() => handleIntervention("CONTINUE_CHECKOUT")}>
                    Continue Checkout
                  </button>
                  <button type="button" className="popup-btn secondary" onClick={handleClose}>
                    Save for Later
                  </button>
                </>
              )}
              {!result.diagnosis && (
                <button type="button" className="popup-btn primary" onClick={handleClose}>
                  Continue Shopping
                </button>
              )}
            </div>
          </>
        )}

        {step === "processing" && (
          <div className="popup-processing">
            <div className="popup-spinner" />
            <p className="popup-processing-text">
              {processingAction === "UPI_RETRY_DRAWER" && "Processing UPI payment..."}
              {processingAction === "EXPRESS_DELIVERY_WAIVER" && "Applying free shipping..."}
              {processingAction === "TARGETED_DISCOUNT" && "Applying discount code..."}
              {processingAction === "CONTINUE_CHECKOUT" && "Preparing your checkout..."}
            </p>
          </div>
        )}

        {step === "success" && (
          <div className="popup-success">
            <div className="popup-success-icon">✓</div>
            <h3 className="popup-title">Payment Successful!</h3>
            <p className="popup-message">Thank you for your purchase. Your order has been confirmed.</p>
            <div className="popup-success-details">
              <div className="popup-success-row">
                <span>Order Total</span>
                <span>₹2,499</span>
              </div>
              <div className="popup-success-row">
                <span>AI Intervention</span>
                <span className="success-badge">Revenue Saved</span>
              </div>
            </div>
            <button type="button" className="popup-btn primary" onClick={handleClose} style={{ marginTop: "1.25rem" }}>
              Continue Shopping
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
