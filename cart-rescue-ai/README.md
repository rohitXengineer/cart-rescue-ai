# Cart Rescue AI

ML-powered cart abandonment detection and multi-agent rescue engine. Scores checkout sessions with XGBoost, diagnoses abandonment root causes, selects margin-safe remediation actions, dispatches notifications, and tracks programme analytics.

## Architecture

```
Clickstream → MLRiskEngine (XGBoost) → risk score
                    ↓ (if risk > threshold)
         CartRescueDecisionEngine
           ├── DiagnosisAgent (rule-based)
           ├── MarginGuardrailAgent (commercial guardrails)
           └── RemediationAgent (action selection)
                    ↓
    AuditLogger (SQLite) + NotificationService (SendGrid/Twilio)
```

| Layer | Technology |
|-------|------------|
| API | FastAPI + Uvicorn |
| ML | XGBoost, scikit-learn, pandas |
| Agents | Rule-based multi-agent pipeline |
| Database | SQLite (audit trail) |
| Notifications | SendGrid (email), Twilio (SMS/WhatsApp) |
| Frontend | React 19 + Vite (dashboard) |

## Quick Start

### 1. Backend (local)

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux

pip install -r requirements.txt
cp .env.example .env

uvicorn backend.app:app --reload --app-dir .
```

Open **http://127.0.0.1:8000** for the dashboard (served from `frontend/dist`).

API docs: **http://127.0.0.1:8000/docs**

### 2. Frontend (development)

```bash
cd frontend
npm install
npm run dev
```

Vite dev server proxies `/api` to `http://127.0.0.1:8000`.

### 3. Docker

```bash
cp .env.example .env
docker compose up --build
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness probe |
| POST | `/api/score-session` | Score session and trigger rescue |
| POST | `/api/conversions` | Record conversion for a session |
| GET | `/api/analytics` | Aggregate rescue metrics |
| GET | `/api/dashboard` | Extended KPIs and breakdowns |

### Example: Score a session

```bash
curl -X POST http://127.0.0.1:8000/api/score-session \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "sess-001",
    "time_on_page": 400,
    "idle_time": 350,
    "payment_failures": 3,
    "cart_value": 320,
    "viewed_shipping": false,
    "cost_basis": 200,
    "email": "shopper@example.com"
  }'
```

## Environment Variables

See [`.env.example`](.env.example). Key settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `RISK_THRESHOLD` | `0.65` | Abandonment probability to trigger rescue |
| `API_KEY` | _(empty)_ | Optional API key for `/api/*` routes |
| `CORS_ORIGINS` | localhost origins | Comma-separated allowed origins |
| `AUDIT_DB_PATH` | `backend/cart_rescue_audit.db` | SQLite database path |
| `SENDGRID_*` / `TWILIO_*` | _(empty)_ | Notification credentials (mock mode when unset) |

## Testing

```bash
pytest -q
```

## Project Structure

```
cart-rescue-ai/
├── backend/
│   ├── app.py              # FastAPI entry point
│   ├── agents.py           # Multi-agent decision engine
│   ├── ml_risk_engine.py   # XGBoost risk scoring
│   ├── services.py         # Session orchestration
│   ├── audit_logger.py     # SQLite audit store
│   ├── notifications.py    # Email/SMS/WhatsApp
│   └── xgboost_abandonment.json
├── frontend/               # React dashboard
├── tests/
├── Dockerfile
└── docker-compose.yml
```

## License

MIT

## Quick demo

Start the backend and run the sample event generator to exercise the ingest and evaluation endpoints:

```bash
uvicorn backend.app:app --reload --app-dir .
python scripts/generate_sample_events.py
```

This posts a few events to `/api/v1/event` and then calls `/api/v1/evaluate-session`.
