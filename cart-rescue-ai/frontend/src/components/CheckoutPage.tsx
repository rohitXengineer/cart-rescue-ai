import { useState } from "react";
import { useEventTracker, type ScoreResult } from "../hooks/useEventTracker";

interface CartItem {
  product: {
    id: string;
    name: string;
    price: number;
  };
  quantity: number;
}

interface Props {
  items: CartItem[];
  total: number;
  onBack: () => void;
  onOrderComplete: (result: ScoreResult) => void;
}

type PaymentMethod = "upi" | "card" | "cod";

export default function CheckoutPage({ items, total, onBack, onOrderComplete }: Props) {
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [phone, setPhone] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("upi");
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { sendEvent, evaluateSession } = useEventTracker();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setProcessing(true);
    setError(null);

    try {
      await sendEvent({ type: "checkout_start", cart_value: total });

      const paymentFailed = Math.random() < 0.4;
      if (paymentFailed && paymentMethod === "upi") {
        await sendEvent({ type: "payment_attempt", success: false });
        await sendEvent({ type: "payment_attempt", success: false });
      }

      const result = await evaluateSession();
      if (result) {
        await sendEvent({ type: "checkout_complete", cart_value: total });
        onOrderComplete(result);
      } else {
        setError("Unable to process checkout. Please try again.");
      }
    } catch {
      setError("Something went wrong. Please try again.");
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className="checkout-page">
      <div className="checkout-header">
        <button type="button" className="secondary" onClick={onBack}>
          ← Back to Shop
        </button>
        <h2>Checkout</h2>
      </div>

      <div className="checkout-layout">
        <form onSubmit={handleSubmit} className="checkout-form">
          <section className="form-section">
            <h3>Delivery Details</h3>
            <div className="form-group">
              <label htmlFor="name">Full Name</label>
              <input
                id="name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="John Doe"
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="address">Address</label>
              <textarea
                id="address"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="123 Main St, City, State - 560001"
                required
                rows={3}
              />
            </div>
            <div className="form-group">
              <label htmlFor="phone">Phone Number</label>
              <input
                id="phone"
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 98765 43210"
                required
              />
            </div>
          </section>

          <section className="form-section">
            <h3>Payment Method</h3>
            <div className="payment-options">
              {[
                { value: "upi", label: "UPI", icon: "📱" },
                { value: "card", label: "Credit / Debit Card", icon: "💳" },
                { value: "cod", label: "Cash on Delivery", icon: "💵" },
              ].map((option) => (
                <label key={option.value} className={`payment-option ${paymentMethod === option.value ? "selected" : ""}`}>
                  <input
                    type="radio"
                    name="payment"
                    value={option.value}
                    checked={paymentMethod === option.value}
                    onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
                  />
                  <span className="payment-icon">{option.icon}</span>
                  <span className="payment-label">{option.label}</span>
                </label>
              ))}
            </div>
          </section>

          <button type="submit" className="place-order-btn" disabled={processing}>
            {processing ? (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                <span className="spinner" style={{ width: 16, height: 16, borderWidth: 2 }} />
                Processing…
              </span>
            ) : (
              `Place Order • ₹${total.toLocaleString()}`
            )}
          </button>

          {error && (
            <div className="error" role="alert">
              <span className="status-dot" style={{ background: "var(--danger)" }} />
              {error}
            </div>
          )}
        </form>

        <aside className="order-summary">
          <h3>Order Summary</h3>
          <ul className="summary-items">
            {items.map((item) => (
              <li key={item.product.id}>
                <span>
                  {item.product.name} × {item.quantity}
                </span>
                <span>₹{(item.product.price * item.quantity).toLocaleString()}</span>
              </li>
            ))}
          </ul>
          <div className="summary-total">
            <span>Total</span>
            <span>₹{total.toLocaleString()}</span>
          </div>
          <div className="summary-note">
            <span className="status-dot" style={{ background: "var(--success)" }} />
            Free shipping on this order
          </div>
        </aside>
      </div>
    </div>
  );
}
