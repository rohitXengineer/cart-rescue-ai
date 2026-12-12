import { useCallback, useEffect, useState } from "react";

interface SessionFeatures {
  time_on_page: number;
  idle_time: number;
  payment_failures: number;
  cart_value: number;
  viewed_shipping: boolean;
}

interface EventPayload {
  session_id: string;
  type: string;
  duration?: number;
  cart_value?: number;
  success?: boolean;
}

interface EvaluatePayload {
  session_id: string;
  cost_basis: number;
  customer_id: string;
  customer_eligible: boolean;
  discount_budget_remaining: number;
  is_holdout_control: boolean;
  email?: string;
  phone?: string;
}

export interface ScoreResult {
  session_id: string;
  risk_score: number;
  diagnosis: string | null;
  action: string;
  decision_latency_ms: number;
  rescue_triggered: boolean;
  confidence_score: number;
  confidence_lower: number;
  confidence_upper: number;
  model_version: string;
  incremental_margin_impact: number;
  expected_discount_cost: number;
  expected_recovery_value: number;
  self_check_passed: boolean;
  self_check_notes: string[];
  channel_used: string;
  cost_per_decision_usd: number;
}

export interface UseEventTrackerResult {
  sessionId: string;
  sendEvent: (event: Omit<EventPayload, "session_id">) => Promise<void>;
  evaluateSession: (overrides?: Partial<EvaluatePayload>) => Promise<ScoreResult | null>;
  features: SessionFeatures | null;
  loading: boolean;
}

const DEFAULT_COST_BASIS = 1500;

export function useEventTracker(): UseEventTrackerResult {
  const [sessionId] = useState(() => `sess-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`);
  const [features, setFeatures] = useState<SessionFeatures | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let startTime = Date.now();
    const interval = setInterval(async () => {
      const now = Date.now();
      const elapsed = now - startTime;
      startTime = now;
      await sendEvent({ type: "page_view", duration: elapsed / 1000 });
    }, 5000);
    return () => clearInterval(interval);
  }, [sessionId]);

  const sendEvent = useCallback(async (event: Omit<EventPayload, "session_id">) => {
    try {
      const response = await fetch("/api/v1/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, ...event }),
      });
      if (!response.ok) return;
      const data = await response.json();
      if (data.features) {
        setFeatures({
          time_on_page: Number(data.features.time_on_page) || 0,
          idle_time: Number(data.features.idle_time) || 0,
          payment_failures: Number(data.features.payment_failures) || 0,
          cart_value: Number(data.features.cart_value) || 0,
          viewed_shipping: Boolean(data.features.viewed_shipping),
        });
      }
    } catch {
      // silently ignore tracking errors
    }
  }, [sessionId]);

  const evaluateSession = useCallback(async (overrides?: Partial<EvaluatePayload>): Promise<ScoreResult | null> => {
    setLoading(true);
    try {
      const payload: EvaluatePayload = {
        session_id: sessionId,
        cost_basis: overrides?.cost_basis ?? DEFAULT_COST_BASIS,
        customer_id: overrides?.customer_id ?? "demo-cust",
        customer_eligible: overrides?.customer_eligible ?? true,
        discount_budget_remaining: overrides?.discount_budget_remaining ?? 100,
        is_holdout_control: overrides?.is_holdout_control ?? false,
        email: overrides?.email,
        phone: overrides?.phone,
      };
      const response = await fetch("/api/v1/evaluate-session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) return null;
      return await response.json();
    } catch {
      return null;
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  return { sessionId, sendEvent, evaluateSession, features, loading };
}
