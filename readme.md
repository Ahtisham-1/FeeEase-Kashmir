# FeeEase Kashmir

FeeEase is a multi-school fee-management platform for schools in Kashmir. It helps school administrators manage students, parents, classes, monthly fee obligations, and payment records. Parents can sign up, link their school profile, view their children's fees, and pay or track outstanding balances.

The project is actively built as a production-oriented application while learning and verifying backend engineering, security, database integrity, testing, and deployment step by step.

## Current status

Implemented on `main`:

- **Multi-school tenant isolation:** School-scoped queries, ownership checks, and `404` cross-school hiding across parents, students, fees, and payments.
- **Authentication & session hardening:**
  - Email registration with hashed OTP verification (`PendingRegistration`, `OTP`) via Brevo.
  - Bcrypt password hashing, signed JWT bearer tokens, logout token revocation (`RevokedToken`), and `GET /api/auth/me`.
  - Controlled admin onboarding (`POST /api/auth/admins`, admin-only, scoped to the creator's `school_id`, audit logged).
  - Phone OTP parent-account linking with phone normalization, hashed OTPs, cooldown/attempt limits, and one-login-per-parent enforcement (`uq_user_parent_id_not_null`).
  - Database-backed IP/user rate limiting (`rate_limiter.py` / `RateLimitEvent`).
- **Centralized access control & API hardening:**
  - Shared `require_student_access` / `get_authorized_student` gate in `backend/app/security.py` closing unlinked-parent (`None == None`) and cross-role access.
  - Strict request schemas (`ConfigDict(extra="forbid")`), `SQL_ECHO` and `/docs` + `/openapi.json` disabled by default, narrowed production CORS origins, and security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store` on `/api/*`).
- **Database integrity, soft archiving & audit logging:**
  - `ondelete="RESTRICT"` foreign keys, `CHECK` constraints (`> 0` / `>= 0`), unique constraints, and `is_active` soft-archive columns on students and parents.
  - Row-level locking (`.with_for_update()`) on deletes, updates, payments, and settlements.
  - Append-only transactional `AuditLog` entries for admin creation, deletions, archive/restore changes, payments, and reversals.
  - Startup pruning of expired records (`cleanup.py`).
- **Payment safety, webhooks & reconciliation:**
  - Server-side `PaymentOrder` intents (one active order per fee, TTL expiry, partial/full state machine in `services/fee_state.py`).
  - Idempotent manual/simulated payment recording (`PaymentIdempotency` with request hash and TTL cleanup) plus `ALLOW_SIMULATED_PAYMENTS` kill switch.
  - Razorpay webhook receiver (`POST /api/webhooks/{provider}/{school_id}`) with payload size cap, signature verification, replay window, and `WebhookEvent` deduplication.
  - Shared atomic settlement logic (`services/payment_settlement.py`) using fixed `FeeObligation -> PaymentOrder` lock order, plus admin payment reversal (`POST /api/payments/{payment_id}/reverse`).
  - Stuck-order reconciliation (`services/payment_reconciliation.py`) wired into a 5-minute background loop in `app/main.py` and a tenant-scoped admin endpoint (`POST /api/payments/orders/reconcile`).
- **Testing & migrations:**
  - 19 Alembic migrations tracked under `backend/migrations/versions/` (latest: `add028015cee`).
  - 14 backend test modules under `backend/tests/` covering auth/OTP lifecycles, session hardening, tenant isolation, admin onboarding, database integrity, class promotion history, rate limiting, payment concurrency, webhooks, rollback/timeout failure paths, and reconciliation.
- **Frontend:**
  - React 19, TypeScript 6, Vite 8, and Tailwind CSS 4 with separate admin (`AdminAddStudentForm`, `AdminAssignFeesForm`, `AdminClassRoster`, `AdminCollectionsSummary`, `AdminEditStudentModal`, `AdminPaymentHistory`, `AdminPromoteClass`) and parent (`ConnectToSchool`, `FeeDetail`, `ParentStudentSelector`, `PayFeesForm`, `PaymentHistory`) views.

### Current limitations (before real schools go live)

- **SMS delivery:** `SMS_PROVIDER` still defaults to `"console"`. Configure a real SMS provider before enabling parent phone OTP in production.
- **Live gateway order creation:** `POST /api/payments/orders` currently generates local stub IDs (`order_local_...`) instead of calling Razorpay's live Orders API.
- **Gateway timeout UX:** Backend gateway HTTP requests time out at 10 seconds (`502`); calm pending/auto-recheck UI handling on the frontend is still open.
- **Pre-launch checklist:** Production dashboard verification (Neon `alembic check` + backup, Render environment variables, `TRUSTED_PROXY_IPS`, `ENVIRONMENT=production`, `ALLOW_SIMULATED_PAYMENTS=false`, fresh secrets, live `/health` and `/docs` `404` checks) has not yet been completed for launch.

## Architecture

```
React 19 + TypeScript + Vite frontend (Vercel)
                  │
                  │ HTTP/JSON + Bearer JWT
                  ▼
FastAPI backend (Docker / Render)
  ├── routes/       HTTP boundary & RBAC
  ├── services/     Settlement, fee state, reconciliation, audit
  ├── adapters/     External payment gateway (Razorpay)
  └── lifespan      DB init, expired-record cleanup, 5-min reconcile loop
                  │
                  │ SQLModel / SQLAlchemy + Alembic
                  ▼
PostgreSQL database (Docker locally / Neon in production)
```

## Repository layout

```
FEE-EASE-PROJECT/
├── backend/
│   ├── app/
│   │   ├── adapters/
│   │   │   └── payment_gateway.py        Razorpay API & webhook signature helpers
│   │   ├── models/                       SQLModel tables and DTO schemas
│   │   ├── routes/                       auth, parents, students, fees, payments, webhooks
│   │   ├── services/                     audit, fee_state, payment_settlement, payment_reconciliation
│   │   ├── cleanup.py                    Expired OTP, token, rate-limit, and idempotency pruning
│   │   ├── database.py                   Engine, SQL_ECHO toggle, and session dependency
│   │   ├── email_service.py              Brevo email OTP delivery
│   │   ├── rate_limiter.py               DB-backed request rate limiting
│   │   ├── security.py                   Password hashing, JWT, OTP hashing, RBAC, student access gate
│   │   ├── sms_service.py                Phone OTP delivery (defaults to console)
│   │   └── main.py                       FastAPI app, CORS, security headers, lifespan loop, /health
│   ├── migrations/versions/              19 Alembic migration scripts
│   ├── tests/                            14 pytest modules
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/                   admin/, parent/, common/
│   │   ├── hooks/                        useAuth, useModalBehavior
│   │   ├── pages/                        LoginPage
│   │   ├── services/                     apiClient, authApi, parentApi, studentApi, feeApi, paymentApi
│   │   ├── types/
│   │   ├── utils/                        feeCalculator, format
│   │   └── App.tsx
│   └── package.json
├── docker-compose.yml                    Local Postgres 16 container on 127.0.0.1:5433
└── readme.md
```

## Backend

### Main models

- `School`: tenant boundary with active status and webhook secret configuration.
- `User`: login identity (`admin` or `parent`), `school_id`, optional unique `parent_id`, and bcrypt password hash.
- `ParentBlueprint` & `StudentBlueprint`: school-scoped guardian and student records with `is_active` soft-archive flag.
- `FeeObligation`: monthly tuition/transport fee obligations with status state machine (`pending`, `partially_paid`, `paid`, `cancelled`).
- `PaymentOrder`: server-side payment intent locking expected amount, currency, TTL, and one active checkout per fee.
- `Payment`: recorded payments (manual/admin or gateway) with metadata and reversal support.
- `PaymentIdempotency` & `WebhookEvent`: idempotency and webhook replay deduplication records.
- `PendingRegistration`, `OTP`, `PhoneOTP`: registration and parent-linking verification records.
- `RevokedToken`, `RateLimitEvent`, `AuditLog`: session revocation, rate limiting, and append-only audit trail.

### Route groups

| Route group | Purpose |
|---|---|
| `/`, `/health` | Root check and database-backed health probe |
| `/api/auth` | Registration, login, `/me`, logout, email/phone OTP, and admin creation (`/admins`) |
| `/api/parents` | Admin parent CRUD and soft archiving |
| `/api/students` | Student CRUD, archiving, class promotion, and parent-scoped reads (`/student/{student_id}`) |
| `/api/fees` | Fee obligation CRUD, filtering/pagination, and bulk class assignment (`/assign`) |
| `/api/payments` | Payment orders (`/orders`), verification (`/orders/{id}/verify`), reconciliation (`/orders/reconcile`), recording, reversal (`/{id}/reverse`), and history |
| `/api/webhooks` | Payment provider webhook ingestion (`/{provider}/{school_id}`) |

### Environment variables

Backend (`backend/.env` locally; hosting dashboard in production):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | JWT signing secret |
| `ALGORITHM` | JWT algorithm (default `HS256`) |
| `PHONE_OTP_SECRET` | Secret used to hash/protect phone OTPs |
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME` | Email OTP delivery via Brevo |
| `SMS_PROVIDER` | Phone OTP provider (default `console`; replace before prod) |
| `ENVIRONMENT` | Set to `production` in prod (drops localhost CORS origins and simulated payment defaults) |
| `CORS_ORIGINS` | Optional comma-separated allowed frontend origins |
| `ENABLE_API_DOCS` | Set to `true` locally to expose `/docs` and `/openapi.json` (hidden by default) |
| `SQL_ECHO` | Set to `true` locally to log SQL queries (off by default) |
| `ALLOW_SIMULATED_PAYMENTS` | Controls simulated parent payments (set `false` in prod) |
| `TRUSTED_PROXY_IPS` | Reverse-proxy IP/CIDR allowlist for accurate client IP rate limiting |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Razorpay API credentials for gateway verification/reconciliation |

Frontend (`frontend/.env`):

```text
VITE_API_URL=http://localhost:8000
```

### Local backend setup

Start PostgreSQL from the repository root (`127.0.0.1:5433`):

```bash
docker compose up -d db
```

Install dependencies, apply migrations, and start the API:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run fastapi dev app/main.py
```

The local API runs at `http://localhost:8000`. Set `ENABLE_API_DOCS=true` if you want `/docs` enabled locally.

### Database migrations and tests

```bash
cd backend
uv run alembic upgrade head
uv run alembic check
DATABASE_URL=postgresql://postgres:password@127.0.0.1:5433/feeease_db uv run python -m pytest -q
```

## Frontend

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server runs at `http://localhost:5173`.

Checks:

```bash
cd frontend
npx tsc -b && npm run build
npm run lint
```

## Deployment

- **Database:** Neon PostgreSQL
- **Backend:** Docker (`python:3.14-slim`, runs `alembic upgrade head` before `uvicorn`) on Render
- **Frontend:** Vercel

## Roadmap & tracking

Detailed feature notes, security audits, pre-launch checklist, and build logs are maintained in Obsidian (next up: final pre-launch verification, frontend gateway timeout UX, and live Razorpay Orders API integration).

This is an actively developed product and learning project; always read current status alongside the limitations above.
