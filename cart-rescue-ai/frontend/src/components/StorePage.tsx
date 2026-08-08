import { useCallback, useEffect, useMemo, useState } from "react";
import CartDrawer from "./CartDrawer";
import { useEventTracker } from "../hooks/useEventTracker";
import { PRODUCTS, type Product } from "../data/products";

interface CartItem {
  product: Product;
  quantity: number;
}

interface Props {
  onCheckout: (items: CartItem[], total: number) => void;
  searchQuery: string;
  selectedCategory: string;
  onCategoryChange: (category: string) => void;
  onProductView?: (productId: string) => void;
  onAddToCart?: (productId: string, price: number) => void;
  onViewShipping?: () => void;
}

const CATEGORY_ICONS: Record<string, string> = {
  Electronics: "💻",
  Audio: "🔊",
  Accessories: "👜",
  Home: "🏠",
  Office: "📎",
  Fashion: "👕",
  Sports: "⚽",
  Beauty: "💄",
  Books: "📚",
};

function ProductImageSVG({ type, size = 120 }: { type: string; size?: number }) {
  const emoji = type;
  return (
    <div className="product-emoji" style={{ fontSize: size * 0.35 }} role="img" aria-label={type}>
      {emoji}
    </div>
  );
}

function StarRating({ rating }: { rating: number }) {
  const full = Math.floor(rating);
  const half = rating - full >= 0.5;
  const stars: string[] = [];
  for (let i = 0; i < 5; i++) {
    if (i < full) stars.push("★");
    else if (i === full && half) stars.push("★");
    else stars.push("☆");
  }
  return <span className="star-rating" aria-label={`${rating} out of 5 stars`}>{stars.join("")}</span>;
}

function QuickViewModal({ product, onClose, onAddToCart }: { product: Product; onClose: () => void; onAddToCart?: (id: string, price: number) => void }) {
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="quick-view-modal" onClick={(e) => e.stopPropagation()}>
        <button type="button" className="modal-close" onClick={onClose}>×</button>
        <div className="quick-view-content">
          <div className="quick-view-image">{product.image}</div>
          <div className="quick-view-details">
            <span className="product-category">{product.category}</span>
            <h2>{product.name}</h2>
            <div className="product-rating">
              <StarRating rating={product.rating} />
              <span className="rating-text">{product.rating} ({product.reviews.toLocaleString()} reviews)</span>
            </div>
            <p className="product-description">{product.description}</p>
            <div className="product-footer">
              <div className="product-price-container">
                <span className="product-price">₹{product.price.toLocaleString()}</span>
                {product.originalPrice && (
                  <span className="product-original-price">₹{product.originalPrice.toLocaleString()}</span>
                )}
              </div>
              <button type="button" className="add-to-cart-btn" onClick={() => { onAddToCart?.(product.id, product.price); onClose(); }}>
                Add to Cart
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function StorePage({
  onCheckout,
  searchQuery,
  selectedCategory,
  onProductView,
  onAddToCart,
  onViewShipping,
}: Props) {
  const [cart, setCart] = useState<CartItem[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const [quickViewProduct, setQuickViewProduct] = useState<Product | null>(null);
  const [wishlist, setWishlist] = useState<Set<string>>(new Set());
  const { sendEvent } = useEventTracker();

  const filtered = PRODUCTS.filter((p) => {
    const matchesCategory = selectedCategory === "All" || p.category === selectedCategory;
    const matchesSearch =
      searchQuery.trim().length === 0 ||
      p.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.category.toLowerCase().includes(searchQuery.toLowerCase()) ||
      p.description.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesCategory && matchesSearch;
  });

  const cartTotal = cart.reduce((sum: number, item: CartItem) => sum + item.product.price * item.quantity, 0);
  const freeShippingThreshold = 999;
  const freeShippingRemaining = Math.max(0, freeShippingThreshold - cartTotal);
  const freeShippingProgress = Math.min(100, (cartTotal / freeShippingThreshold) * 100);

  const trending = useMemo(() => {
    return [...PRODUCTS].sort((a, b) => b.reviews - a.reviews).slice(0, 4);
  }, []);

  const handleProductView = useCallback(
    (product: Product) => {
      sendEvent({ type: "product_view", duration: 3 });
      onProductView?.(product.id);
    },
    [sendEvent, onProductView],
  );

  const addToCart = useCallback(
    (product: Product) => {
      if (!product.inStock) return;
      setCart((prev: CartItem[]) => {
        const existing = prev.find((item: CartItem) => item.product.id === product.id);
        if (existing) {
          return prev.map((item: CartItem) =>
            item.product.id === product.id ? { ...item, quantity: item.quantity + 1 } : item,
          );
        }
        return [...prev, { product, quantity: 1 }];
      });
      setCartOpen(true);
      sendEvent({ type: "add_to_cart", cart_value: product.price });
      onAddToCart?.(product.id, product.price);
    },
    [sendEvent, onAddToCart],
  );

  const toggleWishlist = useCallback((productId: string) => {
    setWishlist((prev) => {
      const next = new Set(prev);
      if (next.has(productId)) next.delete(productId);
      else next.add(productId);
      return next;
    });
  }, []);

  const removeFromCart = useCallback((productId: string) => {
    setCart((prev: CartItem[]) => prev.filter((item: CartItem) => item.product.id !== productId));
  }, []);

  const updateQuantity = useCallback(
    (productId: string, delta: number) => {
      setCart((prev: CartItem[]) =>
        prev
          .map((item: CartItem) =>
            item.product.id === productId ? { ...item, quantity: Math.max(1, item.quantity + delta) } : item,
          )
          .filter((item: CartItem) => item.quantity > 0),
      );
    },
    [],
  );

  const handleCheckoutClick = useCallback(async () => {
    setCartOpen(false);
    await sendEvent({ type: "view_shipping" });
    onViewShipping?.();
    onCheckout(cart, cartTotal);
  }, [sendEvent, onViewShipping, onCheckout, cart, cartTotal]);

  const promos = useMemo(
    () => [
      { title: "Mega Sale", subtitle: "Up to 60% off on electronics", gradient: "linear-gradient(135deg, #667eea 0%, #764ba2 100%)" },
      { title: "Free Shipping", subtitle: "On orders above ₹999", gradient: "linear-gradient(135deg, #f093fb 0%, #f5576c 100%)" },
      { title: "New Arrivals", subtitle: "Check out the latest trends", gradient: "linear-gradient(135deg, #4facfe 0%, #00f2fe 100%)" },
    ],
    [],
  );

  const [promoIndex, setPromoIndex] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setPromoIndex((p) => (p + 1) % promos.length), 5000);
    return () => clearInterval(timer);
  }, [promos.length]);

  return (
    <div className="store-page">
      {/* Promo Banner */}
      <div className="promo-banner" style={{ background: promos[promoIndex].gradient }}>
        <div className="promo-content">
          <div className="promo-badge">Limited Time</div>
          <h2>{promos[promoIndex].title}</h2>
          <p>{promos[promoIndex].subtitle}</p>
          <button type="button" className="promo-cta">Shop Now</button>
        </div>
        <div className="promo-dots">
          {promos.map((_, i) => (
            <button key={i} type="button" className={`promo-dot ${i === promoIndex ? "active" : ""}`} onClick={() => setPromoIndex(i)} />
          ))}
        </div>
      </div>

      {/* Category Hero */}
      {selectedCategory !== "All" && (
        <div className="category-hero">
          <span className="category-hero-icon">{CATEGORY_ICONS[selectedCategory] || "📦"}</span>
          <div>
            <h2>{selectedCategory}</h2>
            <p>{filtered.length} products available</p>
          </div>
        </div>
      )}

      {/* Deals Section */}
      {selectedCategory === "All" && (
        <section id="deals-section" className="deals-section">
          <div className="deals-header">
            <div>
              <h2>🔥 Deals of the Day</h2>
              <p className="deals-subtitle">Today's best deals — ending soon!</p>
            </div>
            <div className="deals-countdown">
              <DealsCountdown />
            </div>
          </div>
          <div className="deals-grid">
            {PRODUCTS.filter((p) => p.originalPrice && p.originalPrice > p.price).slice(0, 8).map((product) => {
              const discount = Math.round(((product.originalPrice! - product.price) / product.originalPrice!) * 100);
              return (
                <div key={product.id} className="deal-card" onClick={() => { handleProductView(product); addToCart(product); }}>
                  <div className="deal-badge">-{discount}%</div>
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
              );
            })}
          </div>
        </section>
      )}

      {/* Trending Section */}
      {selectedCategory === "All" && (
        <section className="trending-section">
          <div className="section-header">
            <div>
              <h2>📈 Trending Now</h2>
              <p className="section-subtitle">Most viewed products this week</p>
            </div>
          </div>
          <div className="trending-grid">
            {trending.map((product, index) => (
              <div key={product.id} className="trending-card" onClick={() => { handleProductView(product); addToCart(product); }}>
                <div className="trending-rank">#{index + 1}</div>
                <div className="deal-image">{product.image}</div>
                <div className="deal-info">
                  <h4>{product.name}</h4>
                  <div className="deal-pricing">
                    <span className="deal-price">₹{product.price.toLocaleString()}</span>
                  </div>
                  <div className="deal-rating">⭐ {product.rating} ({product.reviews.toLocaleString()})</div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Main Product Grid */}
      <div className="store-header">
        <h2>{selectedCategory === "All" ? "Featured Products" : selectedCategory}</h2>
        <p>{filtered.length} products available</p>
      </div>

      <main className="product-grid">
        {filtered.map((product) => (
          <article
            key={product.id}
            className={`product-card ${!product.inStock ? "out-of-stock" : ""} ${wishlist.has(product.id) ? "wishlisted" : ""}`}
            onMouseEnter={() => handleProductView(product)}
          >
            <div className="product-image">
              <ProductImageSVG type={product.image} />
              {product.badge && <span className="product-badge">{product.badge}</span>}
              {!product.inStock && <span className="product-badge out-of-stock-badge">Out of Stock</span>}
            </div>
            <div className="product-details">
              <span className="product-category">{product.category}</span>
              <h3>{product.name}</h3>
              <p className="product-description">{product.description}</p>
              <div className="product-rating">
                <StarRating rating={product.rating} />
                <span className="rating-text">{product.rating} ({product.reviews.toLocaleString()})</span>
              </div>
              <div className="product-footer">
                <div className="product-price-container">
                  <span className="product-price">₹{product.price.toLocaleString()}</span>
                  {product.originalPrice && (
                    <span className="product-original-price">₹{product.originalPrice.toLocaleString()}</span>
                  )}
                </div>
                <div className="product-actions">
                  <button type="button" className="icon-btn small" onClick={() => toggleWishlist(product.id)} aria-label="Add to wishlist">
                    {wishlist.has(product.id) ? "❤️" : "🤍"}
                  </button>
                  <button type="button" className="icon-btn small" onClick={() => setQuickViewProduct(product)} aria-label="Quick view">
                    👁️
                  </button>
                  <button
                    type="button"
                    className={`add-to-cart-btn ${!product.inStock ? "disabled" : ""}`}
                    onClick={() => addToCart(product)}
                    disabled={!product.inStock}
                  >
                    {product.inStock ? "Add to Cart" : "Out of Stock"}
                  </button>
                </div>
              </div>
            </div>
          </article>
        ))}
      </main>

      {/* Quick View Modal */}
      {quickViewProduct && (
        <QuickViewModal
          product={quickViewProduct}
          onClose={() => setQuickViewProduct(null)}
          onAddToCart={onAddToCart}
        />
      )}

      <CartDrawer
        open={cartOpen}
        items={cart}
        total={cartTotal}
        freeShippingRemaining={freeShippingRemaining}
        freeShippingProgress={freeShippingProgress}
        onClose={() => setCartOpen(false)}
        onRemove={removeFromCart}
        onUpdateQuantity={updateQuantity}
        onCheckout={handleCheckoutClick}
      />
    </div>
  );
}

function DealsCountdown() {
  const [timeLeft, setTimeLeft] = useState({ hours: 12, minutes: 34, seconds: 56 });

  useEffect(() => {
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

  return (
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
  );
}
