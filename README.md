# 🛒 Cart Rescue AI

AI Copilot for E-Commerce Checkout — predicts cart abandonment in real time, diagnoses the reason, and automatically recovers revenue through smart interventions.

## Architecture

```
Customer Website
        │
        ▼
Behavior Tracking
        │
        ▼
Feature Builder
        │
        ▼
ML Risk Prediction
        │
        ▼
Diagnosis AI
        │
        ▼
Guardrail AI
        │
        ▼
Decision AI
        │
        ▼
Customer Recommendation
        │
        ▼
Outcome Tracking
        │
        ▼
Business Intelligence Dashboard
```

## Modules

- 🧠 **Risk Prediction Engine** — XGBoost v2.0 with isotonic calibration
- 🔍 **Diagnosis Engine** — Rule-based multi-signal diagnosis (payment failure, shipping, price shopping, passive browsing)
- 🛡️ **Guardrail Engine** — Margin protection, budget caps, consent compliance
- ⚡ **Intervention Engine** — UPI retry, free shipping, targeted discounts, holdout validation
- 📊 **Business Intelligence Dashboard** — Real-time audit log, session replay, explainable AI, business impact simulator
- 📈 **Analytics & Reporting** — Holdout analysis, conversion tracking, latency metrics

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | FastAPI, Python 3.13 |
| ML Engine | XGBoost, scikit-learn, joblib |
| Agents | Multi-agent system with diagnosis, margin guardrail, remediation |
| Frontend | React 19, TypeScript, Vite |
| Database | SQLite (audit trail) |
| Notifications | SendGrid (email), Twilio (SMS/WhatsApp) |

## Quick Start

### Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn backend.app:app --reload --app-dir .
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Environment Variables

Copy `.env.example` to `.env` and configure:
- `SENDGRID_API_KEY` — Email notifications
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` — SMS/WhatsApp
- `VITE_API_BASE` — Frontend API endpoint

## Key Features

- **Real-time Risk Scoring** — Sub-100ms prediction with confidence intervals
- **Explainable AI** — Top contributing factors and rationale for every decision
- **Session Replay** — Full customer journey with AI decision timeline
- **Business Impact Simulator** — Revenue lift comparison with/without AI
- **Merchant Insights** — Automated actionable insights from session data
- **Consent & Compliance** — Channel consent management, DND status, audit trail
- **Holdout Validation** — Statistical significance testing for treatment vs control

## License

MIT
