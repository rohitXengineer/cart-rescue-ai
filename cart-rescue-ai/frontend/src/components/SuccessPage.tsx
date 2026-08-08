interface Props {
  orderTotal: number;
  onContinueShopping: () => void;
}

export default function SuccessPage({ orderTotal, onContinueShopping }: Props) {
  return (
    <div className="success-page">
      <div className="success-card">
        <div className="success-icon">✓</div>
        <h2>Order Confirmed!</h2>
        <p className="success-message">Thank you for your purchase.</p>

        <div className="success-details">
          <div className="success-row">
            <span>Order Total</span>
            <span>₹{orderTotal.toLocaleString()}</span>
          </div>
          <div className="success-row">
            <span>Estimated Delivery</span>
            <span>3-5 Business Days</span>
          </div>
          <div className="success-row">
            <span>Confirmation</span>
            <span className="success-badge">Sent to your phone</span>
          </div>
        </div>

        <button type="button" onClick={onContinueShopping} className="continue-shopping-btn">
          Continue Shopping
        </button>
      </div>
    </div>
  );
}
