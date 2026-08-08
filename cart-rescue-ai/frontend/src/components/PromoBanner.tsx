import { useEffect, useState } from "react";
import CountdownTimer from "./CountdownTimer";

interface Promo {
  id: string;
  title: string;
  subtitle: string;
  bgColor: string;
  textColor: string;
  endTime: Date;
  cta: string;
}

const PROMOS: Promo[] = [
  {
    id: "p1",
    title: "Mega Sale",
    subtitle: "Up to 60% off on electronics",
    bgColor: "linear-gradient(135deg, #667eea 0%, #764ba2 100%)",
    textColor: "#ffffff",
    endTime: new Date(Date.now() + 1000 * 60 * 60 * 24),
    cta: "Shop Now",
  },
  {
    id: "p2",
    title: "Free Shipping",
    subtitle: "On orders above ₹999",
    bgColor: "linear-gradient(135deg, #f093fb 0%, #f5576c 100%)",
    textColor: "#ffffff",
    endTime: new Date(Date.now() + 1000 * 60 * 60 * 48),
    cta: "Explore",
  },
  {
    id: "p3",
    title: "New Arrivals",
    subtitle: "Check out the latest trends",
    bgColor: "linear-gradient(135deg, #4facfe 0%, #00f2fe 100%)",
    textColor: "#ffffff",
    endTime: new Date(Date.now() + 1000 * 60 * 60 * 72),
    cta: "Discover",
  },
];

export default function PromoBanner() {
  const [current, setCurrent] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrent((p) => (p + 1) % PROMOS.length);
    }, 5000);
    return () => clearInterval(timer);
  }, []);

  const promo = PROMOS[current];

  return (
    <div className="promo-banner" style={{ background: promo.bgColor, color: promo.textColor }}>
      <div className="promo-content">
        <div className="promo-badge">Limited Time</div>
        <h2>{promo.title}</h2>
        <p>{promo.subtitle}</p>
        <button type="button" className="promo-cta">{promo.cta}</button>
      </div>
      <div className="promo-countdown">
        <p className="promo-countdown-label">Ends in</p>
        <CountdownTimer endTime={promo.endTime} />
      </div>
      <div className="promo-dots">
        {PROMOS.map((_, i) => (
          <button key={i} type="button" className={`promo-dot ${i === current ? "active" : ""}`} onClick={() => setCurrent(i)} />
        ))}
      </div>
    </div>
  );
}
