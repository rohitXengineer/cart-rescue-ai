/// <reference types="vite/client" />

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

function headers(): HeadersInit {
  const apiKey = import.meta.env.VITE_API_KEY;
  return apiKey ? { "X-API-Key": apiKey, "Content-Type": "application/json" } : { "Content-Type": "application/json" };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...headers(), ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export interface Analytics {
  total_sessions: number;
  recovered_carts: number;
  recovered_revenue: number;
  saved_margin: number;
  holdout_margin_lift: number;
  average_latency: number;
  self_check_pass_rate: number;
  consent_compliance_rate: number;
  incremental_margin_saved: number;
  avg_discount_per_recovery: number;
}

export interface Dashboard {
  total_sessions: number;
  converted_sessions: number;
  conversion_rate: number;
  avg_risk_score: number;
  avg_decision_latency_ms: number;
  holdout_sessions: number;
  treatment_sessions: number;
  action_breakdown: Record<string, number>;
  diagnosis_breakdown: Record<string, number>;
  holdout_margin_lift: number;
  treatment_conversion_rate: number;
  control_conversion_rate: number;
  holdout_validation_p_value: number;
  holdout_validation_significant: boolean;
  incremental_margin_saved: number;
  avg_discount_per_recovery: number;
  consent_compliance_rate: number;
}

export interface ScoreSessionPayload {
  session_id: string;
  time_on_page: number;
  idle_time: number;
  payment_failures: number;
  cart_value: number;
  viewed_shipping: boolean;
  cost_basis: number;
  customer_id?: string;
  customer_eligible?: boolean;
  discount_budget_remaining?: number;
  is_holdout_control?: boolean;
  email?: string;
  phone?: string;
}

export interface ScoreSessionResult {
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

export interface ConversionPayload {
  session_id: string;
  converted: boolean;
  margin_impact?: number;
}

export const DIAGNOSIS_LABELS: Record<string, string> = {
  PAYMENT_FAILURE: "Payment Issue Detected",
  HIGH_SHIPPING: "High Shipping Cost Concern",
  PRICE_SHOPPING: "Price Shopping Behavior",
  PASSIVE_BROWSING: "Browsing Without Intent",
};

export const ACTION_LABELS: Record<string, string> = {
  UPI_RETRY_DRAWER: "Send UPI Retry Reminder",
  EXPRESS_DELIVERY_WAIVER: "Offer Free Express Shipping",
  TARGETED_DISCOUNT: "Send 5% Discount Code",
  DO_NOTHING: "No Intervention Needed",
};

export const SCENARIO_FEATURES: Record<string, Omit<ScoreSessionPayload, "session_id">> = {
  payment_failure: {
    time_on_page: 420,
    idle_time: 310,
    payment_failures: 2,
    cart_value: 2499,
    viewed_shipping: true,
    cost_basis: 1500,
  },
  high_shipping: {
    time_on_page: 180,
    idle_time: 120,
    payment_failures: 0,
    cart_value: 2499,
    viewed_shipping: true,
    cost_basis: 1500,
  },
  price_shopping: {
    time_on_page: 400,
    idle_time: 80,
    payment_failures: 0,
    cart_value: 2499,
    viewed_shipping: false,
    cost_basis: 1500,
  },
  idle_customer: {
    time_on_page: 90,
    idle_time: 60,
    payment_failures: 0,
    cart_value: 2499,
    viewed_shipping: false,
    cost_basis: 1500,
  },
  normal_checkout: {
    time_on_page: 120,
    idle_time: 20,
    payment_failures: 0,
    cart_value: 2499,
    viewed_shipping: true,
    cost_basis: 1500,
  },
};

export const generateSessionId = () => `sess-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

export const api = {
  getAnalytics: () => request<Analytics>("/api/analytics"),
  getDashboard: () => request<Dashboard>("/api/dashboard"),
  getAuditLog: (limit?: number) => request<{ sessions: AuditSession[] }>(`/api/v1/audit-log${limit ? `?limit=${limit}` : ""}`),
  getActiveSessions: () => request<{ sessions: ActiveSession[] }>("/api/v1/active-sessions"),
  getSessionTimeline: (sessionId: string) => request<SessionTimeline>(`/api/v1/session/${encodeURIComponent(sessionId)}/timeline`),
  getBusinessInsights: () => request<BusinessInsights>("/api/v1/business-insights"),
  scoreSession: (payload: ScoreSessionPayload) =>
    request<ScoreSessionResult>("/api/score-session", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  recordConversion: (payload: ConversionPayload) =>
    request<{ session_id: string; converted: boolean; margin_impact: number }>("/api/conversions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export interface AuditSession {
  session_id: string;
  timestamp: string;
  risk_score: number;
  diagnosis: string;
  selected_action: string;
  is_holdout_control: boolean;
  converted: boolean;
  margin_impact: number;
  decision_latency_ms: number;
  cart_value: number;
  confidence_score: number;
}

export interface ActiveSession {
  session_id: string;
  time_on_page: number;
  idle_time: number;
  payment_failures: number;
  cart_value: number;
  viewed_shipping: boolean;
  last_event_ts: number;
}

export interface SessionTimeline {
  session_id: string;
  timestamp: string;
  risk_score: number;
  diagnosis: string;
  selected_action: string;
  decision_latency_ms: number;
  is_holdout_control: boolean;
  converted: boolean;
  margin_impact: number;
  cart_value: number;
  self_check_passed: boolean;
  incremental_margin: number;
  discount_cost: number;
  recovery_value: number;
  channel_used: string;
  consent_compliant: boolean;
  confidence_score: number;
  top_features: Record<string, { importance: number; value: number }>;
  session_timeline: Array<{
    step: string;
    time: string;
    detail?: string;
    type?: "event" | "ai" | "customer" | "outcome";
  }>;
}

export interface BusinessInsights {
  insights: Array<{
    type: string;
    title: string;
    description: string;
    severity: string;
  }>;
  diagnosis_breakdown: Array<{
    diagnosis: string;
    total: number;
    converted: number;
    avg_risk: number;
  }>;
  action_effectiveness: Array<{
    action: string;
    total: number;
    recovered: number;
    avg_discount: number;
  }>;
  recent_7d: {
    sessions: number;
    recovered: number;
    revenue: number;
  };
}
