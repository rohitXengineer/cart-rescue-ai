# Cart Rescue AI

Investigate when checkout sessions stall and compare interventions with a holdout group. This local demo uses synthetic data. Its estimates cannot establish a real merchant's revenue lift.

## Try the demo

From the repository root with Docker Compose v2, run the following command and open http://127.0.0.1:8000 after startup. No provider credentials are needed.

~~~sh
docker compose up --build --wait
~~~

Use the storefront or open /docs and submit the payload below to POST /api/score-session. Inspect /api/v1/audit-log. Repeat with a different session ID and is_holdout_control set to true to see the no-action path. Use POST /api/conversions to record a subsequent purchase. Stop with docker compose down.

~~~json
{"session_id":"demo-1","time_on_page":400,"idle_time":350,"payment_failures":3,"cart_value":320,"viewed_shipping":false,"cost_basis":200}
~~~

## Architecture

~~~mermaid
flowchart LR
    Store[React checkout] --> API[FastAPI]
    API --> Score[XGBoost risk score]
    Score -->|above threshold| Decision[Diagnosis and margin check]
    Decision --> Audit[(SQLite or PostgreSQL)]
    Decision -->|consent and eligible action| Task[Background notification]
    Task -->|reserve session| Audit
    API -->|conversion| Audit
    Audit --> Dashboard[Analytics and holdout comparison]
~~~

The audit includes low-risk checkouts so subsequent conversions have a matching session. Event aggregation is in memory. Run one API process for the demo. Use distinct session IDs. Replaying a score preserves recorded conversion and margin. One persistent notification reservation per session prevents competing workers from starting duplicate delivery jobs. Provider retries use the existing retry policy. A crash after reservation can lose delivery, and ambiguous provider timeouts can still duplicate a message. A durable outbox and provider idempotency keys would be needed for stronger guarantees.

## Storage

SQLite persists in the audit-data volume. For a separate local PostgreSQL 16 database, stop the default stack first and run the following.

~~~sh
docker compose -f docker-compose.yml -f compose.postgres.yml up --build --wait
~~~

The override uses demo-only credentials on the internal network. For a standalone API set CART_DATABASE_URL to a PostgreSQL DSN. Versioned SQL files in backend/migrations run transactionally at startup under a database lock. Existing SQLite records stay in SQLite. Back up before upgrading. To revert the demo, stop with the same two compose files and start the default stack.

## Native development

From the root with an activated Python 3.12 or 3.13 environment and Node 22, run these commands. For hot reload, run npm --prefix frontend run dev separately. Vite proxies API requests to port 8000.

~~~sh
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run build
python -m pytest -q --cov=backend
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
~~~

The PostgreSQL test needs TEST_POSTGRES_URL pointing at a disposable database. CI includes database integration, coverage, TypeScript, the frontend build and a Compose smoke test.

## Measured performance

| Local Windows run | Median | p95 | p99 |
|---|---:|---:|---:|
| Warm prediction, 500 generated sessions | 4.0 ms | 6.7 ms | 8.7 ms |
| Loopback HTTP, 100 low-risk requests, 4 clients | 40.4 ms | 63.0 ms | 72.1 ms |

Run python -m scripts.evaluate for the [model evaluation](docs/model.json). The synthetic generator used seed 2026. ROC AUC was 0.693 and the Brier score was 0.223. The generator resembles training data. Validate against a time-separated merchant dataset before drawing business conclusions.

Run python -m scripts.load_demo against a disposable local server to reproduce the [HTTP exercise](docs/http.json). Both processes used OMP_NUM_THREADS=1. The HTTP sample excludes intervention delivery and external network latency. JSON request logs include the route template, status and time to response headers.

## Operating limits

Keep the demo on localhost with fictitious data. Do not put private keys in Vite variables. Email and SMS require affirmative consent. Provider credentials are optional. Before public deployment, add authenticated access to merchant data, isolate tenants, review logging and retention, and verify opt-outs. Holdout assignment comes from the caller. Use stable randomized assignment and adequate sample sizes before interpreting the two-sided conversion test.

## Private deployment

Use the Render blueprint with a dedicated PostgreSQL URL and TLS. It sets CART_PRIVATE=1 and generates an API_KEY. Use operator as the browser username and the generated key as password over HTTPS. The service rejects missing or short keys in private mode. Do not put this key in a browser bundle. This is a single-operator evaluation app with simulated checkout. It does not capture payments. Only expose it to trusted users. Configure provider credentials only after reviewing delivery and consent requirements.

## Browser deployment

[Open the browser lab](https://rohitxengineer.github.io/cart-rescue-ai/). The dashboard uses up to 100 scores in this tab. The public version runs the bundled XGBoost trees and isotonic calibration locally, then applies illustrative intervention rules. Payments, delivery, and margin recovery are simulated. Use the private API to evaluate the full decision pipeline.

Build with npm --prefix frontend run build -- --base /cart-rescue-ai/ then python browser/build.py and python -m browser.check. Publish frontend/dist only after the comparison succeeds.
