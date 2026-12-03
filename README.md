# Trek Together

Trek Together is a full-stack trekking management application. Trekkers can
discover treks and manage bookings, staff can manage assigned treks and
participants, and administrators can manage users, staff, treks, and bookings.
The repository includes a Vue web client, a Flask API, background workers, a
containerized deployment, and monitoring configuration.

> **Interview guide:** [`interview.md`](./interview.md) contains project
walkthrough prompts and technical questions about the architecture and design
trade-offs.

## What the project demonstrates

- Role-based workflows for trekkers, staff, and administrators.
- A Vue 3 single-page application with role-aware navigation and dashboards.
- A Flask REST API backed by SQLAlchemy and PostgreSQL.
- Booking inventory protections, database constraints, optimistic versioning,
  and transaction boundaries.
- Cookie-based JWT authentication, refresh-token rotation and revocation,
  CSRF protection, and API rate limiting.
- Idempotent sandbox payments and signed, replay-safe webhook processing.
- Redis cache-aside reads with a dedicated cache instance, stampede protection,
  TTL jitter, and database fallback when the optional cache is unavailable.
- Celery jobs for notifications, reports, exports, and transactional outbox
  dispatch.
- Structured logs, request correlation IDs, Prometheus metrics, Grafana
  dashboards, Loki log collection, and optional OpenTelemetry tracing.
- Docker Compose deployment with migrations, health checks, persistent data,
  and two API instances behind Nginx.

## Architecture

```text
Browser
  |
  v
Nginx (:8080) ---- serves the Vue frontend
  |
  +--------------- routes API requests to either Flask/Gunicorn instance
                          |
              +-----------+-----------+
              |                       |
          PostgreSQL            Redis (auth state,
          (source of truth)      rate limits, Celery)
                                      |
                                  Celery worker
                                  and scheduler

Flask API ---- Redis cache (optional, evictable)

Prometheus + Grafana | Loki + Promtail | Jaeger (tracing)
```

PostgreSQL is the source of truth for users, treks, bookings, and payments.
Redis used for security state and Celery is kept separate from the bounded,
evictable cache Redis. The API writes transactional outbox events with the
associated database changes; a scheduled Celery task dispatches them for
background processing. Outbox delivery is at-least-once, so downstream
operations should be idempotent.

The production Compose stack includes PostgreSQL, both Redis instances, a
one-shot migration service, two API instances, a Celery worker and beat
scheduler, the frontend, Nginx, and monitoring services. Compose-managed
volumes persist database, Grafana, Loki, and generated-file data.

## Main workflows

### Trekker

Register or sign in, browse available treks, book a place, view or cancel
bookings, update a profile, and request a booking-history export. The payment
flow is a **sandbox demonstration only**; it does not charge a real payment
method or integrate with a production payment provider.

### Staff

View assigned treks and participants, update trek activity and slot
availability, and manage participant booking status.

### Administrator

Manage users and staff, create and approve treks, assign staff, manage bookings,
view dashboard statistics, and export reports.

The frontend provides role-specific routes and navigation. The API also
enforces authorization; hiding a page in the browser is not the security
boundary.

## Run the full stack

### Requirements

- Docker with the Compose plugin, **or** Podman with a Compose provider
  installed.
- Git.

### Configure secrets

From the repository root, copy the example files:

```powershell
Copy-Item .\.env.example .\.env
Copy-Item .\backend\.env.example .\backend\.env
```

Edit both `.env` files before starting the stack:

- Set `POSTGRES_PASSWORD` and `GRAFANA_PASSWORD` in the root `.env`.
- Set distinct, randomly generated `SECRET_KEY` and `JWT_SECRET_KEY` values in
  `backend\.env` (at least 32 characters each).
- Set a strong `PAYMENT_WEBHOOK_SECRET` in `backend\.env`.
- Configure `MAIL_*` settings if you want the application to send email.

Do not commit either `.env` file. They are ignored by Git; commit only the
example files, which contain placeholders.

### Start

With Docker Compose:

```powershell
docker compose up --build -d
docker compose ps
```

With Podman, ensure a Compose provider is available in the same shell where you
run `podman compose`. For example, install the provider into your active Python
environment, start the Podman machine, then start the stack:

```powershell
python -m pip install podman-compose
podman machine start
podman compose up --build -d
```

Open the application at <http://localhost:8080>. Nginx serves the frontend and
routes API requests. The stack runs database migrations before the API and
worker services start.

Monitoring endpoints:

| Service | Address |
| --- | --- |
| Grafana | <http://localhost:3000> |
| Prometheus | <http://localhost:9090> |
| Jaeger UI | <http://localhost:16686> |

Grafana's initial password comes from `GRAFANA_PASSWORD` in the root `.env`.
The Prometheus and Grafana ports are bound to localhost. Promtail is configured
for Docker's container API; container log discovery under Podman may require
configuring Podman's Docker-compatible socket.

To stop the stack:

```powershell
docker compose down
```

Add `--volumes` only if you intentionally want to delete persistent database
and monitoring data.

## Local development

For the API, use Python 3.13 (the version used in CI) and install the backend
dependencies:

```powershell
Set-Location .\backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

The Flask development server listens on `http://127.0.0.1:8000` by default.
Without an explicit database URL, the application uses a local SQLite
database. Redis-backed features need a running Redis service; email delivery
also needs valid SMTP settings.

For the frontend, use Node.js 22.18 or newer:

```powershell
Set-Location .\frontend
npm ci
npm run dev
```

The Vite development server runs on its default local port. For a full
integrated local experience, use the Compose stack and access it through
Nginx at port 8080.

## API overview

The API uses cookie-based JWTs. Browser clients must send credentials with
requests; tokens are not stored in `localStorage`.

| Prefix | Examples |
| --- | --- |
| `/api` | Registration, login, refresh, logout, current-user details, public statistics |
| `/user` | Trek browsing, bookings, profile, booking-history exports |
| `/staff` | Assigned treks, participants, slot and activity updates |
| `/admin` | User/staff management, trek and booking administration, reports |
| `/api/payments` | Sandbox booking payments and payment webhooks |
| `/health` | Liveness and readiness checks |
| `/metrics` | Prometheus metrics; not exposed through the public Nginx route |

See the route modules under `backend/routes/` for the full endpoint list.

## Background processing and reliability

- Celery workers send booking and account emails and generate reports and
  booking-history exports.
- Celery beat schedules daily trek reminders, monthly reports, and frequent
  outbox dispatch.
- Outbox events are committed with their related database changes. Dispatch
  retries use backoff and eventually move repeatedly failing events to a
  dead-letter state.
- Payment creation requires an idempotency key. Webhooks are signature-checked
  and deduplicated by event ID.
- Health checks distinguish process liveness from dependency readiness.
- The database migration adds booking/inventory safeguards and the outbox.
  Back up an existing database before applying migrations; the migration
  intentionally stops if existing rows violate the new constraints.

## Tests and checks

Backend tests use a temporary SQLite database and mocked Redis:

```powershell
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q --ignore=migrations
```

Frontend unit tests and production build:

```powershell
Set-Location .\frontend
npm ci
npm run test:unit -- --run
npm run build
```

GitHub Actions also runs backend Ruff lint/format checks, security scans,
frontend lint and unit tests, and container image build checks. The workflow
files under `.github/workflows/` are the source of truth for CI commands.

## Load testing

The backend contains Autocannon scripts for auth, admin, user, staff, payment,
read, write, contention, and spike scenarios. Against a running local stack:

```powershell
Set-Location .\backend
npm ci
$env:BENCH_URL = "http://localhost:8080"
node .\scripts\run-all.js
```

The complete sequence includes pauses for configured login rate limits and can
take several minutes. Run load tests only against an environment you control.

## Backups

PowerShell scripts are provided for PostgreSQL backup and restore:

```powershell
.\scripts\backup-postgres.ps1
.\scripts\restore-postgres.ps1 -BackupFile .\backups\treks-YYYYMMDD-HHmmss.dump
```

Review the scripts and verify a backup before using them on important data.

## Repository map

```text
backend/       Flask API, SQLAlchemy models, migrations, Celery jobs, and tests
frontend/      Vue 3 application
docker-compose.yml
               Local multi-service deployment
nginx/         Reverse-proxy configuration
prometheus/    Scrape configuration and alert rules
grafana/       Provisioned dashboards and data sources
loki/          Loki configuration
promtail/      Container log collection configuration
scripts/       Developer setup and PostgreSQL backup/restore scripts
interview.md   Project walkthrough and interview preparation questions
```
