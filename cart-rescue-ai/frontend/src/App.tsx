import { useCallback, useEffect, useState } from "react";
import StorePage from "./components/StorePage";
import CheckoutPage from "./components/CheckoutPage";
import ScenarioModal from "./components/ScenarioModal";
import InterventionPopup from "./components/InterventionPopup";
import SuccessPage from "./components/SuccessPage";
import AdminDashboard from "./components/AdminDashboard";
import SupportModal from "./components/SupportModal";
import { useEventTracker, type ScoreResult } from "./hooks/useEventTracker";

function getInitialTheme(): "light" | "dark" {
  const stored = localStorage.getItem("theme");
  if (stored === "light" || stored === "dark") {
    return stored;
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

type AppView = "customer" | "admin";
type AppState = "shopping" | "checkout" | "scenario" | "ai_processing" | "intervention" | "success";

interface CartItem {
  product: {
    id: string;
    name: string;
    price: number;
  };
  quantity: number;
}

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(getInitialTheme);
  const [appView, setAppView] = useState<AppView>("customer");
  const [appState, setAppState] = useState<AppState>("shopping");
  const [aiResult, setAiResult] = useState<ScoreResult | null>(null);
  const [scenarioLoading, setScenarioLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("All");
  const [cartItems, setCartItems] = useState<CartItem[]>([]);
  const [cartTotal, setCartTotal] = useState(0);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [supportOpen, setSupportOpen] = useState(false);

  const { evaluateSession, loading } = useEventTracker();

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("theme", theme);
  }, [theme]);

  const refreshAnalytics = useCallback(() => {
    setRefreshTrigger((k) => k + 1);
  }, []);

  const handleCheckout = useCallback((items: CartItem[], total: number) => {
    setCartItems(items);
    setCartTotal(total);
    setAppState("checkout");
    setAiResult(null);
  }, []);

  const handleOrderComplete = useCallback(
    async (result: ScoreResult) => {
      setAiResult(result);
      setAppState("ai_processing");
      await new Promise((resolve) => setTimeout(resolve, 1800));
      setAppState("intervention");
    },
    [],
  );

  const handleSelectScenario = useCallback(
    async (scenarioKey: string) => {
      setScenarioLoading(true);
      try {
        const overrides: Record<string, Record<string, unknown>> = {
          payment_failure: { payment_failures: 2, viewed_shipping: true },
          high_shipping: { viewed_shipping: true },
          price_shopping: { viewed_shipping: false },
          idle_customer: { idle_time: 60 },
          normal_checkout: { viewed_shipping: true },
        };

        const result = await evaluateSession(overrides[scenarioKey]);
        if (result) {
          setAiResult(result);
          setAppState("intervention");
        }
      } catch {
        setAppState("checkout");
      } finally {
        setScenarioLoading(false);
      }
    },
    [evaluateSession],
  );

  const handleCloseIntervention = useCallback(() => {
    setAppState("success");
    setAiResult(null);
  }, []);

  const handleActionTaken = useCallback(() => {
    refreshAnalytics();
  }, [refreshAnalytics]);

  const handleContinueShopping = useCallback(() => {
    setAppState("shopping");
    setAiResult(null);
    setCartItems([]);
    setCartTotal(0);
  }, []);

  const handleDealsClick = useCallback(() => {
    setAppState("shopping");
    setSelectedCategory("All");
    setSearchQuery("");
    setTimeout(() => {
      const el = document.getElementById("deals-section");
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
      } else {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    }, 100);
  }, []);

  const handleSupportClick = useCallback(() => {
    setSupportOpen(true);
  }, []);

  const handleShopClick = useCallback(() => {
    setAppState("shopping");
    setSelectedCategory("All");
    setSearchQuery("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const isCustomerView = appView === "customer";

  return (
    <div className="layout">
      <header className="header">
        <div className="header-brand">
          <div className="logo-icon" aria-hidden="true">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z" />
              <line x1="3" y1="6" x2="21" y2="6" />
              <path d="M16 10a4 4 0 0 1-8 0" />
            </svg>
          </div>
          <div>
            <h1>🛒 Cart Recovery AI</h1>
            <p>AI Checkout Assistant — plugs into any e-commerce platform to prevent cart abandonment</p>
          </div>
        </div>
        <div className="header-actions">
          <div className="header-nav">
            <button type="button" className="nav-link active" onClick={handleShopClick}>Shop</button>
            <button type="button" className="nav-link" onClick={handleDealsClick}>Deals</button>
            <button type="button" className="nav-link" onClick={handleSupportClick}>Support</button>
          </div>
          <div className="header-divider" aria-hidden="true" />
          <div className="view-toggle">
            <button
              type="button"
              className={`toggle-btn ${isCustomerView ? "active" : ""}`}
              onClick={() => setAppView("customer")}
            >
              Store
            </button>
            <button
              type="button"
              className={`toggle-btn ${!isCustomerView ? "active" : ""}`}
              onClick={() => setAppView("admin")}
            >
              Admin Dashboard
            </button>
          </div>
          <div className="search-bar">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.35-4.35" />
            </svg>
            <input
              type="text"
              placeholder="Search products..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
          <button type="button" className="icon-btn" aria-label="Notifications">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
              <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
            </svg>
            <span className="notification-dot" />
          </button>
          <button
            type="button"
            className="icon-btn"
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            aria-label="Toggle dark mode"
          >
            {theme === "dark" ? (
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2" />
                <path d="M12 20v2" />
                <path d="m4.93 4.93 1.41 1.41" />
                <path d="m17.66 17.66 1.41 1.41" />
                <path d="M2 12h2" />
                <path d="M20 12h2" />
                <path d="m6.34 17.66-1.41 1.41" />
                <path d="m19.07 4.93-1.41 1.41" />
              </svg>
            ) : (
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
              </svg>
            )}
          </button>
        </div>
      </header>

      {isCustomerView && (
        <div className="ai-banner">
          <div className="ai-banner-content">
            <span className="ai-banner-icon">🛡️</span>
            <div>
              <strong>Cart Rescue AI</strong> is active.
              <span className="ai-banner-hint">Monitoring checkout behavior and ready to assist if needed.</span>
            </div>
          </div>
        </div>
      )}

      <main>
        {isCustomerView ? (
          <>
            {appState === "shopping" && (
              <StorePage
                onCheckout={handleCheckout}
                searchQuery={searchQuery}
                selectedCategory={selectedCategory}
                onCategoryChange={setSelectedCategory}
              />
            )}

            {appState === "checkout" && (
              <CheckoutPage
                items={cartItems}
                total={cartTotal}
                onBack={() => setAppState("shopping")}
                onOrderComplete={handleOrderComplete}
              />
            )}

            {appState === "ai_processing" && (
              <div className="ai-processing">
                <div className="ai-processing-content">
                  <div className="ai-processing-spinner" />
                  <h3>AI is analyzing checkout behavior</h3>
                  <p>Predicting abandonment risk and selecting the best intervention...</p>
                </div>
              </div>
            )}

            <ScenarioModal
              open={appState === "scenario"}
              onClose={() => setAppState("checkout")}
              onSelectScenario={handleSelectScenario}
              loading={scenarioLoading || loading}
            />

            {aiResult && appState === "intervention" && (
              <div className="panel">
                <InterventionPopup
                  result={aiResult}
                  onClose={handleCloseIntervention}
                  onAction={handleActionTaken}
                  onConversionRecorded={refreshAnalytics}
                />
              </div>
            )}

            {appState === "success" && <SuccessPage orderTotal={cartTotal} onContinueShopping={handleContinueShopping} />}
          </>
        ) : (
          <AdminDashboard refreshTrigger={refreshTrigger} />
        )}
      </main>

      <footer className="footer">
        <div className="footer-grid">
          <div className="footer-col">
            <div className="footer-brand">
              <div className="logo-icon" aria-hidden="true">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z" />
                  <line x1="3" y1="6" x2="21" y2="6" />
                  <path d="M16 10a4 4 0 0 1-8 0" />
                </svg>
              </div>
              <span>Cart Rescue AI</span>
            </div>
            <p className="footer-desc">AI-powered cart abandonment prevention for modern e-commerce. Monitor, predict, and recover lost revenue in real time.</p>
            <div className="footer-social">
              <a href="#" className="social-link" aria-label="Twitter">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M22 4s-.7 2.1-2 3.4c1.6 10-9.4 17.3-18 11.6 2.2.1 4.4-.6 6-2C3 15.5.5 9.6 3 5c2.2 2.6 5.6 4.1 9 4-.9-4.2 4-6.6 7-3.8 1.1 0 3-1.2 3-1.2z" />
                </svg>
              </a>
              <a href="#" className="social-link" aria-label="GitHub">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.28 1.15-.28 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4" />
                  <path d="M9 18c-4.51 2-5-2-7-2" />
                </svg>
              </a>
              <a href="#" className="social-link" aria-label="LinkedIn">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z" />
                  <rect width="4" height="12" x="2" y="9" />
                  <circle cx="4" cy="4" r="2" />
                </svg>
              </a>
            </div>
          </div>
          <div className="footer-col">
            <h4>Shop</h4>
            <ul className="footer-links">
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleDealsClick(); }}>All Products</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); setSelectedCategory("Electronics"); }}>Electronics</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); setSelectedCategory("Fashion"); }}>Fashion</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); setSelectedCategory("Home"); }}>Home & Living</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleDealsClick(); }}>Deals</a></li>
            </ul>
          </div>
          <div className="footer-col">
            <h4>Support</h4>
            <ul className="footer-links">
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleSupportClick(); }}>Help Center</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleSupportClick(); }}>Shipping Info</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleSupportClick(); }}>Returns</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleSupportClick(); }}>Contact Us</a></li>
              <li><a href="#" onClick={(e) => { e.preventDefault(); handleSupportClick(); }}>FAQ</a></li>
            </ul>
          </div>
          <div className="footer-col">
            <h4>Company</h4>
            <ul className="footer-links">
              <li><a href="#">About</a></li>
              <li><a href="#">Careers</a></li>
              <li><a href="#">Press</a></li>
              <li><a href="#">Privacy</a></li>
              <li><a href="#">Terms</a></li>
            </ul>
          </div>
          <div className="footer-col footer-newsletter">
            <h4>Stay Updated</h4>
            <p>Get the latest deals and AI-powered shopping insights.</p>
            <form className="newsletter-form" onSubmit={(e) => e.preventDefault()}>
              <input type="email" placeholder="Enter your email" />
              <button type="submit" className="primary">Subscribe</button>
            </form>
            <div className="payment-methods">
              <span className="payment-label">We accept:</span>
              <div className="payment-icons">
                <span className="payment-icon">💳</span>
                <span className="payment-icon">🏦</span>
                <span className="payment-icon">📱</span>
                <span className="payment-icon">💵</span>
              </div>
            </div>
          </div>
        </div>
        <div className="footer-bottom">
          <p>© {new Date().getFullYear()} Cart Rescue AI. All rights reserved. Made with ❤️ for better shopping experiences.</p>
        </div>
      </footer>
      <SupportModal open={supportOpen} onClose={() => setSupportOpen(false)} />
    </div>
  );
}
