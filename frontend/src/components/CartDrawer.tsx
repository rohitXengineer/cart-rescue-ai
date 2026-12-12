interface CartItem {
  product: {
    id: string;
    name: string;
    price: number;
  };
  quantity: number;
}

interface Props {
  open: boolean;
  items: CartItem[];
  total: number;
  freeShippingRemaining?: number;
  freeShippingProgress?: number;
  onClose: () => void;
  onRemove: (id: string) => void;
  onUpdateQuantity: (id: string, delta: number) => void;
  onCheckout: () => void;
}

export default function CartDrawer({
  open,
  items,
  total,
  freeShippingRemaining = 0,
  freeShippingProgress = 0,
  onClose,
  onRemove,
  onUpdateQuantity,
  onCheckout,
}: Props) {
  return (
    <>
      {open && <div className="drawer-overlay" onClick={onClose} aria-hidden="true" />}
      <aside className={`cart-drawer ${open ? "open" : ""}`} aria-label="Shopping cart">
        <div className="drawer-header">
          <h3>Shopping Cart ({items.length})</h3>
          <button type="button" className="drawer-close" onClick={onClose} aria-label="Close cart">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {freeShippingRemaining > 0 && (
          <div className="free-shipping-bar">
            <div className="free-shipping-text">
              🚚 Add ₹{freeShippingRemaining.toLocaleString()} more for <strong>FREE Shipping</strong>
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${freeShippingProgress}%` }} />
            </div>
          </div>
        )}

        {freeShippingRemaining === 0 && items.length > 0 && (
          <div className="free-shipping-achieved">
            🎉 You qualify for <strong>FREE Shipping</strong>!
          </div>
        )}

        <div className="drawer-body">
          {items.length === 0 ? (
            <div className="drawer-empty">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="9" cy="21" r="1" />
                <circle cx="20" cy="21" r="1" />
                <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
              </svg>
              <p>Your cart is empty</p>
            </div>
          ) : (
            <ul className="cart-items">
              {items.map((item) => (
                <li key={item.product.id} className="cart-item">
                  <div className="cart-item-info">
                    <span className="cart-item-name">{item.product.name}</span>
                    <span className="cart-item-price">₹{item.product.price.toLocaleString()}</span>
                  </div>
                  <div className="cart-item-actions">
                    <div className="quantity-control">
                      <button type="button" onClick={() => onUpdateQuantity(item.product.id, -1)} aria-label="Decrease quantity">−</button>
                      <span>{item.quantity}</span>
                      <button type="button" onClick={() => onUpdateQuantity(item.product.id, 1)} aria-label="Increase quantity">+</button>
                    </div>
                    <button type="button" className="remove-btn" onClick={() => onRemove(item.product.id)} aria-label="Remove item">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                      </svg>
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {items.length > 0 && (
          <div className="drawer-footer">
            <div className="cart-total">
              <span>Total</span>
              <span className="cart-total-amount">₹{total.toLocaleString()}</span>
            </div>
            <button type="button" className="checkout-btn" onClick={onCheckout}>
              Proceed to Checkout
            </button>
          </div>
        )}
      </aside>
    </>
  );
}
