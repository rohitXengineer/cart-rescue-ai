import { useMemo, useState } from "react";
import { type Product, PRODUCTS } from "../data/products";

interface Props {
  onAddToCart?: (productId: string, price: number) => void;
  onProductView?: (productId: string) => void;
}

export default function DealsSection({ onAddToCart, onProductView }: Props) {
  const [timeLeft, setTimeLeft] = useState({
    hours: 12,
    minutes: 34,
    seconds: 56,
  });

  const deals = useMemo(() => {
    return PRODUCTS.filter((p) => p.originalPrice && p.originalPrice > p.price).slice(0, 8);
  }, []);

  useMemo(() => {
    const endTime = new Date();
    endTime.setHours(23, 59, 59, 999);
    const update = () => {
      const now = new Date();
      const diff = Math.max(0, endTime.getTime() - now.getTime());
      setTimeLeft({
        hours: Math.floor(diff / (1000 * 60 * 60)),
        minutes: Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60)),
        seconds: Math.floor((diff % (1000 * 60)) / 1000),
      });
    };
    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, []);

  const discount = (product: Product) =>
    product.originalPrice ? Math.round(((product.originalPrice - product.price) / product.originalPrice) * 100) : 0;

  const handleAdd = (product: Product) => {
    if (!product.inStock) return;
    onAddToCart?.(product.id, product.price);
    onProductView?.(product.id);
  };

  return (
    <section className="deals-section">
      <div className="deals-header">
        <div>
          <h2>🔥 Deals of the Day</h2>
          <p className="deals-subtitle">Today's best deals — ending soon!</p>
        </div>
        <div className="deals-countdown">
          <span className="deals-countdown-label">Ends in</span>
          <div className="countdown">
            <div className="countdown-item">
              <span className="countdown-value">{String(timeLeft.hours).padStart(2, "0")}</span>
              <span className="countdown-label">HRS</span>
            </div>
            <span className="countdown-sep">:</span>
            <div className="countdown-item">
              <span className="countdown-value">{String(timeLeft.minutes).padStart(2, "0")}</span>
              <span className="countdown-label">MIN</span>
            </div>
            <span className="countdown-sep">:</span>
            <div className="countdown-item">
              <span className="countdown-value">{String(timeLeft.seconds).padStart(2, "0")}</span>
              <span className="countdown-label">SEC</span>
            </div>
          </div>
        </div>
      </div>
      <div className="deals-grid">
        {deals.map((product) => (
          <div key={product.id} className="deal-card" onClick={() => handleAdd(product)}>
            <div className="deal-badge">-{discount(product)}%</div>
            <div className="deal-image">{product.image}</div>
            <div className="deal-info">
              <h4>{product.name}</h4>
              <div className="deal-pricing">
                <span className="deal-price">₹{product.price.toLocaleString()}</span>
                <span className="deal-original">₹{product.originalPrice?.toLocaleString()}</span>
              </div>
              <div className="deal-rating">⭐ {product.rating} ({product.reviews.toLocaleString()})</div>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
