# BS backend

## Setup

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```

The API runs on `http://localhost:8000`.

Run Redis before using caching, JWT revocation, or background tasks. In separate
terminals from the `backend` directory, start the Celery worker and scheduler:

```powershell
celery -A celery_.celery_config.celery worker --loglevel=info --pool=solo
celery -A celery_.celery_config.celery beat --loglevel=info
```

The worker sends password-reset, booking confirmation/cancellation, and
upcoming-trek reminder emails and generates monthly HTML reports. Configure the
`MAIL_*` settings in `.env` to enable email. Booking notifications are queued
after a booking is saved; a running Celery worker is required to send them.
The demo payment flow updates booking status only; it does not charge a payment
method.

- `POST /api/register` validates the request and creates a user.
- `POST /api/login` validates credentials and sets HttpOnly access and refresh cookies.
- `POST /api/refresh` exchanges the refresh cookie for a new access cookie.
- `GET /api/me` reads the access cookie and returns the current user.
- `POST /api/logout` clears both JWT cookies.
- JWT IDs are stored in Redis when revoked; logout revokes the current access and refresh tokens, and refresh rotation revokes the previous refresh token.
- Requests receive a validated `X-Correlation-ID` (or a generated ID) that is returned in the response and included with structured request/user logs. Booking outbox events and Celery task headers preserve that context.
- `GET /api/public/statistics` returns public aggregate metrics with no personal data.
- Trekker history CSV exports are queued as jobs and expose owner-checked status and download endpoints under `/user/bookings/export`.

The frontend must send requests with credentials. JWTs are deliberately not stored in
`localStorage`; JavaScript-readable token storage makes token theft through XSS much
easier. In production, set `JWT_COOKIE_SECURE=True`, use HTTPS, enable JWT cookie CSRF
protection, and restrict CORS to the real frontend origin.

Cache-aside JSON caches use a separate Redis pool, bounded per-key stampede
locks, TTL jitter, and corruption invalidation. Cache Redis is memory-bounded
with LRU eviction; JWT revocation, rate limits, OTPs, and Celery use the
non-evicting state Redis. Cache reads fall back to the database during cache
outages, and failed invalidation can leave only TTL-bounded stale display data;
resource authorization and booking inventory are checked against PostgreSQL,
never trusted from cache.

## Production operations

```powershell
Copy-Item .\.env.example .\.env
Copy-Item .\backend\.env.example .\backend\.env
# Replace all placeholders; use distinct random signing/webhook secrets and strong alphanumeric database/Grafana passwords.
docker compose up --build -d
docker compose ps
```

The API is served through Nginx at `http://localhost`. Compose reads production
settings from `backend/.env`; it refuses placeholder or short signing secrets,
requires Secure JWT cookies and CSRF protection, and requires a separately
configured database password. A one-shot migration service upgrades the
database before either backend instance or worker starts, avoiding concurrent
schema upgrades in the multi-instance deployment.
PostgreSQL, a non-evicting Redis for security state and Celery, a bounded
evictable cache Redis, two application instances, Celery workers, Prometheus
and Grafana are included in the Compose stack.
Grafana and Prometheus are bound to localhost ports 3000 and 9090; backend
metrics are not exposed through the public Nginx route. Worker-generated report
and export files use a shared persistent volume so either backend instance can
serve them.

The database migration adds optimistic versions, inventory constraints, an
active-booking uniqueness guard, and the transactional outbox. Before applying
it to existing data, take a backup. The migration stops with an explicit error
if existing inventory or active bookings violate the new constraints.
Outbox delivery is at-least-once: the dispatcher can republish after a crash
between broker publish and database commit, so email delivery is not exactly-once.
Broker publication failures use jittered backoff and move to `dead_letter` after
12 attempts; email tasks also have bounded retries.

```powershell
flask --app app db upgrade
flask --app app db migrate -m "describe the schema change"
```

Create and restore PostgreSQL backups with:

```powershell
.\scripts\backup-postgres.ps1
.\scripts\restore-postgres.ps1 -BackupFile .\backups\treks-YYYYMMDD-HHmmss.dump
```
