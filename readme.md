# FeeEase

Multi-school fee management platform built for schools in Kashmir. Admins manage students, parents, classes, monthly tuition/transport billing, and collections. Parents sign up, link their school record by phone OTP, check dues, and pay online or track receipts.

Most student-project CRUD apps break the moment real money or multiple schools show up: two tabs pay the same bill twice, a phone loses signal after the bank debits the account, or one school reads another school's students by changing an ID in the URL. This codebase is built around preventing those failure modes in the database and at the API boundary—not just in the UI.

## How the hard parts are handled

- **Tenant isolation by default.** Every parent, student, fee, and payment query is scoped to the authenticated user's `school_id`. Cross-school ID lookups return `404` instead of confirming a record exists. A single centralized gate (`require_student_access` / `get_authorized_student` in `backend/app/security.py`) protects student reads across routes—closing the classic `None == None` IDOR bug when an unlinked parent requests an unlinked student.
- **One path settles money, under locks.** Browser verification, Razorpay webhooks, and background reconciliation all funnel into `settle_gateway_payment` (`backend/app/services/payment_settlement.py`), which acquires row locks in a fixed order (`FeeObligation -> PaymentOrder`) to avoid deadlocks and double-crediting. Late captures, cancelled fees, and overpayments are preserved as `OVERPAYMENT_REFUND_NEEDED` instead of silently disappearing or over-crediting balances.
- **Idempotency at every layer.** Client payment writes require request-hashed keys (`PaymentIdempotency`) with TTL cleanup. Webhook ingestion (`POST /api/webhooks/{provider}/{school_id}`) caps payloads at 1 MB, verifies HMAC signatures, enforces a 5-minute replay window, and deduplicates events via `WebhookEvent`. Manual order creation enforces one active `PaymentOrder` per fee with a partial unique index.
- **Recovery when the network drops.** A background loop in `app/main.py` sweeps stale orders every 5 minutes (`reconcile_stuck_orders`), and admins have a school-scoped manual trigger (`POST /api/payments/orders/reconcile`). Read transactions are rolled back before outbound gateway HTTP calls so Postgres connections are never held open waiting on external APIs, and per-order `SQLAlchemyError` isolation keeps one bad row from aborting the batch.
- **Financial history is never silently destroyed.** Foreign keys use `ondelete="RESTRICT"`, amounts are guarded by database `CHECK` constraints, and parents/students soft-archive via `is_active` instead of cascading deletes. Admin creation, deletes, archive/restore toggles, payments, and reversals write append-only `AuditLog` entries inside the same transaction as the state change.
- **Secure defaults.** Strict DTOs (`extra="forbid"`), bcrypt password hashing, JWT logout revocation (`RevokedToken`), DB-backed rate limiting (`RateLimitEvent`), and one-login-per-parent enforcement (`uq_user_parent_id_not_null`). SQL query logging, `/docs`, and `/openapi.json` are off by default, CORS narrows in `ENVIRONMENT=production`, and `/api/*` responses set `nosniff`, `DENY`, `Referrer-Policy`, and `Cache-Control: no-store`.

## Architecture

```text
React 19 + TypeScript + Vite (Vercel)
              │  HTTPS / JSON + Bearer JWT
              ▼
FastAPI API (Docker / Render)
  ├── Security edge     JWT revocation, RBAC, school scope, rate limits, security headers
  ├── Payment paths     1. Browser verify      POST /api/payments/orders/{id}/verify
  │                     2. Razorpay webhook    POST /api/webhooks/razorpay/{school_id}
  │                     3. Reconcile sweep     5-min lifespan loop + POST /orders/reconcile
  │                            │
  │                            ▼
  │                     settle_gateway_payment()  [lock: FeeObligation → PaymentOrder]
  └── Background work   Startup expired-record cleanup + periodic stuck-order sweep
              │
              ▼
PostgreSQL (Docker locally / Neon in production)
  ├── 19 Alembic migrations (head: add028015cee)
  └── RESTRICT FKs, CHECK constraints, partial unique indexes, append-only AuditLog
```

## Open gaps before live school traffic

1. **SMS provider:** `SMS_PROVIDER` currently defaults to `console`. Wire a real provider before enabling parent phone OTP in production.
2. **Live gateway order creation:** `POST /api/payments/orders` currently issues local stub IDs (`order_local_...`) rather than calling Razorpay's Orders API.
3. **Timeout UX:** Slow gateway responses abort with `502` after the backend timeout; calm "checking payment status" UI handling and auto-recheck are still open.
4. **Live environment audit:** Final Neon (`alembic check` + backup), Render (`ENVIRONMENT=production`, `TRUSTED_PROXY_IPS`, `ALLOW_SIMULATED_PAYMENTS=false`, fresh secrets), and live `/health` + `/docs` (`404`) verification remain before onboarding real schools.

## API surface

| Prefix | What it handles |
|---|---|
| `/`, `/health` | Root check and DB-backed health probe (`SELECT 1`, returns `503` if DB is down) |
| `/api/auth` | Signup + email OTP, login, `/me`, logout revocation, phone OTP parent linking, scoped admin creation (`/admins`) |
| `/api/parents` | Admin parent CRUD and soft archiving |
| `/api/students` | Student CRUD, archiving, class promotion, and parent-scoped reads (`/student/{student_id}`) |
| `/api/fees` | Fee obligations (`pending`, `partially_paid`, `paid`, `cancelled`), filtering/pagination, bulk class assign (`/assign`) |
| `/api/payments` | Payment orders (`/orders`), verify (`/orders/{id}/verify`), reconcile (`/orders/reconcile`), recording, reversal (`/{id}/reverse`), history |
| `/api/webhooks` | Signature-verified provider webhooks (`/{provider}/{school_id}`) |

## Stack & layout

- **Backend:** Python 3.14, FastAPI, SQLModel / SQLAlchemy, Alembic, PostgreSQL (`psycopg2`), bcrypt, PyJWT, pytest (`uv`).
- **Frontend:** React 19, TypeScript 6, Vite 8, Tailwind CSS 4.
- **Infra:** Docker (`python:3.14-slim`, runs `alembic upgrade head` before `uvicorn`), Neon PostgreSQL, Render, Vercel.

```text
backend/
  app/
    adapters/       payment_gateway.py (Razorpay HTTP + webhook HMAC verification)
    models/         School, User, Parent/StudentBlueprint, FeeObligation, Payment*,
                    WebhookEvent, AuditLog, RevokedToken, RateLimitEvent, PendingRegistration, OTP, PhoneOTP
    routes/         auth, parents, students, fees, payments, webhooks
    services/       payment_settlement, payment_reconciliation, fee_state, audit
    security.py     Hashing, JWT, OTP protection, RBAC, centralized student access gate
    rate_limiter.py DB-backed rate limiter
    cleanup.py      Expired OTP / token / idempotency / rate-limit pruning
    main.py         App setup, CORS, security headers, lifespan cleanup & reconcile loop
  migrations/       19 Alembic revisions
  tests/            14 pytest integration & concurrency suites (real Postgres)
frontend/
  src/
    components/     admin/, parent/, common/
    services/       Typed fetch client + domain API modules
    hooks/          useAuth, useModalBehavior
    pages/          LoginPage
docker-compose.yml  Local Postgres 16 bound to 127.0.0.1:5433
```

## Running locally

Start PostgreSQL (`127.0.0.1:5433`, user `postgres`, password `password`, db `feeease_db`):

```bash
docker compose up -d db
```

Backend:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run fastapi dev app/main.py
```

Tests run against real PostgreSQL (not SQLite mocks) so row locks, `CHECK` constraints, and partial unique indexes are actually exercised:

```bash
cd backend
DATABASE_URL=postgresql://postgres:password@127.0.0.1:5433/feeease_db uv run python -m pytest -q
uv run alembic check
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Checks:

```bash
cd frontend
npx tsc -b && npm run build
npm run lint
```

## Environment variables

Backend (`backend/.env` locally; Render dashboard in production):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY`, `ALGORITHM` | JWT signing secret and algorithm (default `HS256`) |
| `PHONE_OTP_SECRET` | Secret for phone OTP hashing |
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME` | Email OTP delivery via Brevo |
| `SMS_PROVIDER` | Phone OTP provider (defaults to `console`) |
| `ENVIRONMENT` | Set to `production` in prod (drops localhost CORS origins and simulated payment defaults) |
| `CORS_ORIGINS` | Optional comma-separated origin override |
| `ENABLE_API_DOCS` | Set `true` locally to expose `/docs` and `/openapi.json` (hidden by default) |
| `SQL_ECHO` | Set `true` locally to log SQL (off by default) |
| `ALLOW_SIMULATED_PAYMENTS` | Kill switch for simulated parent payments (`false` in prod) |
| `TRUSTED_PROXY_IPS` | Reverse-proxy IP/CIDR allowlist for client IP rate limiting |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Razorpay credentials for gateway verification and reconciliation |

Frontend (`frontend/.env`):

```text
VITE_API_URL=http://localhost:8000
```

## Deployment

- **Database:** Neon PostgreSQL
- **Backend:** Render (Docker image runs `alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`)
- **Frontend:** Vercel (`https://fee-ease-react-green.vercel.app`)

Per-school webhook secrets are stored on `School.webhook_secret`.
