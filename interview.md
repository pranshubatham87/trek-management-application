# Trek Together — Senior Engineer Interview Preparation

> **How to use this file:** Read every question cold, write your answer on paper or out loud, then check against the codebase. The goal is not to memorise answers but to be able to draw the system on a whiteboard and defend every architectural decision.

---

## Table of Contents

1. [Project Walkthrough](#1-project-walkthrough)
2. [System Architecture](#2-system-architecture)
3. [Flask & Python Backend](#3-flask--python-backend)
4. [Database & SQLAlchemy](#4-database--sqlalchemy)
5. [Caching Strategy (Redis)](#5-caching-strategy-redis)
6. [Authentication & Security](#6-authentication--security)
7. [Async Jobs & Celery](#7-async-jobs--celery)
8. [API Design & Idempotency](#8-api-design--idempotency)
9. [Rate Limiting](#9-rate-limiting)
10. [Observability — Prometheus, Grafana, Loki](#10-observability--prometheus-grafana-loki)
11. [Infrastructure — Nginx, Gunicorn, Docker](#11-infrastructure--nginx-gunicorn-docker)
12. [Load Testing & Performance](#12-load-testing--performance)
13. [Code-Writing Questions](#13-code-writing-questions)
14. [System Design Questions](#14-system-design-questions)
15. [Production Incident Handling](#15-production-incident-handling)
16. [Trade-offs & Decision Defence](#16-trade-offs--decision-defence)
17. [Behavioural / Culture Fit](#17-behavioural--culture-fit)

---

## 1. Project Walkthrough

> *These are the first questions any interviewer asks. Have a 2-minute pitch ready.*

1. Walk me through what Trek Together does and who the users are.
2. Describe the entire request lifecycle — from the browser hitting the URL to the database row being written and the response returning.
3. What was the hardest technical problem you solved in this project? What made it hard?
4. If you had to rewrite this project today with everything you've learned, what would you change first?
5. What is the difference between how an admin, a staff member, and a trekker interact with the system? How is that enforced in the code?
6. How does a booking go from "user clicks Book" to "user receives a confirmation email"? Name every system component that touches that flow.
7. How many total services are running in your docker-compose? What would break first if each one went down?
8. What does the outbox pattern do in this project and why was it needed?

---

## 2. System Architecture

### Conceptual

9. Draw the architecture on a whiteboard. Label every network hop between the browser and PostgreSQL.
10. Where is your single point of failure? How would you eliminate it?
11. Why do you have two Redis instances (`redis` and `redis-cache`)? What would go wrong if you used one?
12. Explain the difference between `redis` (broker/state) and `redis-cache` (cache-aside). What happens to the application if the cache Redis dies vs if the broker Redis dies?
13. You have 2 gunicorn workers per backend instance and 2 backend instances. That is 4 sync workers total. What is the theoretical maximum concurrent requests you can serve without queueing? How does nginx factor into this?
14. What is the memory layout of a gunicorn sync worker? Why do sync workers block on I/O?
15. Explain `PROMETHEUS_MULTIPROC_DIR`. Why is it needed? What breaks if you omit it in a multi-worker setup?
16. Why does the `ProcessCollector` need to be explicitly added to the custom `CollectorRegistry` in multiprocess mode when it registers itself automatically in single-process mode?
17. The `migrate` container exits after running `flask db upgrade`. Why does `podman restart` on the backend containers fail because of this? What does that tell you about Podman's dependency model?

### Distributed Systems

18. This system uses both a database (PostgreSQL) and a message broker (Redis/Celery). What guarantees does each provide?
19. What is the difference between at-least-once and exactly-once delivery? Which does your Celery setup provide? How could you upgrade to exactly-once?
20. If the backend crashes after writing a booking to the database but before enqueuing the Celery email task, what happens? How does the outbox pattern solve this?
21. What is a split-brain scenario? Can it happen in your current setup?
22. What consistency model does your cache use (strong, eventual, monotonic read)? Give an example where a user could read stale data.
23. Explain the CAP theorem in terms of this project. When you lose the Redis cache instance, what trade-off does the application make?

---

## 3. Flask & Python Backend

24. What is the difference between `flask run` and `gunicorn -c gunicorn_conf.py app:app`? Why can't you use `flask run` in production?
25. What is the Flask application context? What is the request context? Give one example from this codebase where confusing them would cause a bug.
26. What does `@app.before_request` do in `telemetry.py`? What would happen if an exception is raised inside it?
27. Explain the `g` object. Why is `g.user_id` set in `before_request` rather than being read on every endpoint that needs it?
28. What is `teardown_request` used for in `telemetry.py`? Why is it needed in addition to `after_request`?
29. The `handle_redis_unavailable` error handler catches `RedisError` and returns HTTP 503. What is the difference between this and catching the exception inside each route function?
30. Why does `config.py` have both `DevelopmentConfig` and `ProductionConfig`? What specific production settings differ and why are they dangerous in development?
31. What does `TRUSTED_PROXY_HOPS=1` do? What attack does it prevent if set incorrectly?
32. What is the purpose of `correlation_id` / `request_id`? How is it passed between nginx and Flask?
33. How does Flask-Migrate (Alembic) know which migrations to run? What is in the `alembic_version` table?
34. Explain what `SQL_LOCK_TIMEOUT=5s` and `SQL_STATEMENT_TIMEOUT=30s` protect against.

---

## 4. Database & SQLAlchemy

35. Walk me through the database schema. What are the foreign key relationships? Draw the ERD.
36. What is `SQL_POOL_SIZE=5` and `SQL_MAX_OVERFLOW=5`? With 2 workers per instance and 2 instances, how many total PostgreSQL connections can be open simultaneously?
37. What is `SQL_POOL_RECYCLE=1800`? What problem does it solve? What happens if you set it too low?
38. What is a database connection pool exhaustion? How would you detect it in this project? What would the user experience be?
39. Explain `SELECT FOR UPDATE`. Where does this project rely on it (or should)? What is the difference between `FOR UPDATE` and `FOR SHARE`?
40. What is an N+1 query problem? Give a specific example of where it could occur in this project's ORM code.
41. What is the difference between `session.add()`, `session.flush()`, and `session.commit()`? Give a scenario where flushing without committing is useful.
42. What is a database deadlock? Give a concrete example with two transactions in this project that could deadlock each other. How does PostgreSQL handle it?
43. What does `autoretry_for=(Exception,)` on the Celery booking task do if a `DeadlockDetectedError` is raised mid-task?
44. Explain database migrations in production. What is the risk of a migration that adds a `NOT NULL` column to a table with millions of rows? How do you do it safely?
45. What is an index? Which columns in your schema definitely need indexes? Name one that is missing and explain the query it would speed up.
46. What is `VACUUM` in PostgreSQL? When does it run automatically? Why does heavy INSERT/UPDATE/DELETE load require more frequent vacuuming?
47. What is the difference between `SERIALIZABLE`, `REPEATABLE READ`, `READ COMMITTED`, and `READ UNCOMMITTED` isolation levels? Which does SQLAlchemy use by default? Is that appropriate for booking slots?

---

## 5. Caching Strategy (Redis)

48. Explain the cache-aside pattern as implemented in this project. Walk through the read path step by step (cache hit, cache miss, error fallback).
49. What is a cache stampede / thundering herd? How does `CACHE_LOCK_TTL=30` prevent it? What is the Redis primitive used?
50. What is `CACHE_TTL_JITTER=0.2`? Why is adding randomness to TTLs important in a clustered system?
51. What is the difference between `CACHE_REDIS_MAX_CONNECTIONS=32` and `REDIS_MAX_CONNECTIONS=32`? Could they be the same pool?
52. If the cache Redis (`redis-cache`) goes down, the `handle_redis_unavailable` handler returns 503. But cache misses should degrade gracefully, not error. How is the distinction between "required Redis" and "optional cache Redis" made in the code?
53. What is Redis eviction? The cache Redis is configured with `maxmemory-policy allkeys-lru`. What happens when it fills up? What would happen with `noeviction`?
54. How would you invalidate a cache entry after a write? Name two strategies and explain their trade-offs.
55. What is a `wait_fallback` result in `CACHE_LOOKUPS`? When does it happen and what does it mean for the user?
56. Explain the difference between Redis `EXPIRE` and `EXPIREAT`. Which is safer for distributed systems and why?

---

## 6. Authentication & Security

57. Explain the JWT access + refresh token pattern. Why are there two tokens instead of one long-lived one?
58. Why are JWTs stored in `HttpOnly` cookies instead of `localStorage`? What attack does `HttpOnly` prevent? What attack does it NOT prevent?
59. What is CSRF? How does `JWT_COOKIE_CSRF_PROTECT=true` defend against it? What is the `X-CSRF-Token` header pattern?
60. What is `JWT_COOKIE_SAMESITE=Lax`? What would `Strict` break? What would `None` allow?
61. Explain refresh token rotation. If a refresh token is used twice (replay attack), what should happen? Is that implemented here?
62. What is a JWT blacklist? Where is it stored in this project? What happens if that storage fails?
63. What does RBAC stand for? How is it implemented — is it middleware, a decorator, or inline checks? What would a privilege escalation attack look like against this system?
64. How is the `PAYMENT_WEBHOOK_SECRET` verified? What algorithm? What would happen if the comparison used `==` instead of `hmac.compare_digest()`?
65. What is a timing attack? Why is `hmac.compare_digest` immune to it?
66. What does `JWT_COOKIE_SECURE=true` do? Why is it `false` in development?
67. What is the `CORS_ORIGINS` setting protecting against? What attack does CORS prevent? What attack does it NOT prevent?
68. If an attacker steals a valid access token from memory (e.g., a process dump), what can they do? How would you limit the blast radius?
69. What is `FLASK_DEBUG=false` protecting against? What specific information leaks in debug mode?
70. What is a SQL injection attack? Pick any endpoint in this project and explain why it is or is not vulnerable.

---

## 7. Async Jobs & Celery

71. What is the difference between a Celery **worker** and Celery **beat**? What would break if beat went down but the worker stayed up?
72. Explain the outbox pattern. Why is writing to the outbox in the same database transaction as the booking important?
73. What does `autoretry_for=(Exception,)` with `max_retries=5` and `retry_backoff=True` mean? What is exponential backoff? What is retry jitter and why should you add it?
74. What is a "poison pill" message in a Celery queue? How would you detect and handle it in production?
75. What happens to a Celery task if the worker crashes mid-execution? Is the task re-queued? Under what Celery acknowledgement mode?
76. What is the difference between `CELERY_TASK_ACKS_LATE = True` and the default `acks_early`? Which is safer for the email task?
77. The `dispatch_outbox` task runs every ~15 seconds. What happens if it takes longer than 15 seconds to execute? What is Celery's behaviour with overlapping beat schedules?
78. What is the Redis `BRPOP` command and how does Celery use it? What happens to pending tasks if Redis restarts?
79. If `MAIL_SERVER` is wrong, the email task silently retries 5 times then drops the task. How would you detect this in production without reading logs manually?
80. What is the difference between `send_task()` and calling a task with `.delay()`?

---

## 8. API Design & Idempotency

81. What is an idempotency key? Why is it needed for the payment endpoint specifically?
82. Walk through what happens if the same `Idempotency-Key` header is sent twice to `POST /api/payments/sandbox/bookings/:id/payment`. What is returned the second time? How is this stored?
83. What HTTP status code should a duplicate idempotency key return — 200 or 201? Justify your answer.
84. What is the difference between idempotency and at-most-once semantics?
85. The booking endpoint returns 409 for a duplicate booking. Is booking inherently idempotent? How does the idempotency key interact with the booking uniqueness constraint?
86. Why does `GET /user/treks` not need an idempotency key but `POST /user/treks/:id/book` does?
87. What is REST? Name two REST constraints this API follows and one it violates.
88. What is HATEOAS? Is it implemented here? Should it be?
89. What is the difference between HTTP 400, 409, 422, and 429? Give a concrete example of each from this project.
90. How does the `X-Correlation-ID` header help with debugging a distributed system?
91. What is pagination? The `/admin/users?page=1&per_page=10` endpoint uses offset pagination. What is the problem with offset pagination on large datasets? What is the alternative?

---

## 9. Rate Limiting

92. What is `DEFAULT_RATE_LIMIT=300 per hour`? What happens to the 301st request?
93. Rate limiting is per-IP. What problem does this create in a system behind a load balancer or NAT? How does `TRUSTED_PROXY_HOPS=1` mitigate it?
94. The login endpoint is `10/min`. The register endpoint is `5/hour`. Why are these different? What attack does each defend against?
95. Where is rate limit state stored? What happens if that Redis fails? Does Flask-Limiter fail open or closed?
96. What is a sliding window rate limiter vs a fixed window rate limiter? Which does Flask-Limiter use by default? What is the burst problem with fixed windows?
97. How would you implement a user-level rate limit instead of IP-level? What would need to change in the code?
98. During load testing, auth + admin together exhaust the 10/min login budget causing the subsequent user bench to 429. What does this tell you about the rate limit design for multi-service test environments?
99. What is a leaky bucket algorithm? How does it differ from token bucket?

---

## 10. Observability — Prometheus, Grafana, Loki

100. What is the difference between a Counter, a Gauge, and a Histogram in Prometheus? Give one example of each from this codebase.
101. What does `rate(http_requests_total[1m])` compute? Why can't you use `http_requests_total` directly in a time-series graph?
102. What is `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))`? What does `le` stand for? What does `sum by (le)` do?
103. Why is `HTTP_IN_FLIGHT` declared as a `Gauge` with `multiprocess_mode='livesum'` and not a Counter?
104. What is `generate_latest()` and what format does it produce? Why does Prometheus scrape `/metrics` via HTTP instead of pushing?
105. What is Loki? How is it different from Prometheus? What does Promtail do?
106. What is a structured log? Why does this project use JSON logging in production?
107. The `TraceContextFilter` injects `trace_id` and `span_id` into log records. What is OpenTelemetry and why does it need a Jaeger backend?
108. If `process_cpu_seconds_total` is not appearing in Grafana, name three possible root causes and how you would diagnose each.
109. What is `changes(up{job="trekking-backends"}[30m])`? What does a value of 4 mean?
110. What is a recording rule in Prometheus? When would you use one instead of a dashboard query?
111. What is Grafana provisioning? Why is it used instead of configuring dashboards through the UI?

---

## 11. Infrastructure — Nginx, Gunicorn, Docker

112. What is `least_conn` in the nginx upstream block? How does it differ from `round_robin`?
113. What is `max_fails=1 fail_timeout=5s` in nginx? What happens when a backend fails 1 request? When does nginx try it again?
114. The nginx `events {}` block was empty, limiting connections to 1024 by default. After your fix it allows 32,768. What is `worker_connections`? Can nginx handle more connections than `worker_connections`?
115. What does `proxy_next_upstream error timeout http_502 http_503 http_504` do? Is this safe for all requests? What is the risk for POST requests?
116. What is the difference between nginx `worker_processes auto` and a fixed number? What does `auto` resolve to?
117. What is `worker_rlimit_nofile 65535`? What is a file descriptor limit? Why does nginx need high FD limits?
118. What is the difference between gunicorn sync workers and async workers (gevent/eventlet)? Which would handle 10,000 concurrent connections better?
119. What does `bind = "0.0.0.0:8000"` mean? Why can't you use `localhost:8000` inside Docker?
120. What is `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for`? What would happen to the Flask rate limiter if this header was not set?
121. What is a Docker layer cache? Why does the Dockerfile put `COPY requirements.txt .` and `RUN pip install` before `COPY . .`?
122. What is the difference between a Docker bind mount and a named volume? The prometheus multiprocess dir is in `/tmp` inside the container — what happens to it on container restart?
123. What is `healthcheck` in docker-compose? How does `condition: service_healthy` on the backend dependency work?
124. Why does `podman stop` + `podman start` NOT pick up new environment variables from `env_file`, while `docker compose up --force-recreate` would?

---

## 12. Load Testing & Performance

125. What is autocannon? How is it different from Apache JMeter or Locust?
126. What does `maxConnectionRequests: N` do in autocannon? Why is it important for the sequential auth flow test?
127. The existing bench scripts use 5 connections for the staff bench instead of the default. Why? What was the symptom that led to this change?
128. At 5000 concurrent connections hitting the read endpoints, what will be the first component to saturate? Walk through the queue depth at each layer.
129. The load-spike.js script ramps from 10 to 20,000 connections hitting `/user/treks`. What will the throughput curve look like? Draw the shape of req/s vs concurrency.
130. What is Little's Law? Apply it to this system: if average latency is 2.7 seconds at 10 connections, what is the max throughput?
131. Why do 20,000 concurrent connections require expanding Windows ephemeral ports from 16,384 to 64,510?
132. The write load test uses a unique `Idempotency-Key` per request. Why? What would happen if all 500 connections used the same key?
133. What is a p99 latency? Why is p99 more useful than average latency for capacity planning?
134. What is the difference between throughput and concurrency? A system can have high concurrency with low throughput — give a scenario where that happens in this project.
135. How would you detect a memory leak in gunicorn workers during the load test? What metric would you watch?

---

## 13. Code-Writing Questions

> *For each question, write working Python or JavaScript code — not pseudocode.*

---

**Q1. Implement a cache-aside decorator**

Write a Python decorator `@cache(key_fn, ttl_seconds)` that:
- Checks Redis for the key returned by `key_fn(*args, **kwargs)`
- Returns cached JSON if hit
- Calls the wrapped function on miss, stores result, returns it
- If Redis raises any exception, calls the function directly (fail-open)
- Adds ±20% TTL jitter

```python
# Target usage:
@cache(key_fn=lambda trek_id: f"trek:{trek_id}", ttl_seconds=300)
def get_trek(trek_id):
    return db.session.get(Trek, trek_id)
```

---

**Q2. Implement refresh token rotation with replay detection**

Write the Flask route `POST /api/refresh` that:
1. Reads the refresh token from the HTTP-only cookie
2. Checks a Redis set `blacklist:{jti}` to detect replay
3. Blacklists the used refresh token (`SETEX` for remaining TTL)
4. Issues a new access token and a new refresh token
5. Returns 401 if the token is already blacklisted (replay attack)

---

**Q3. Implement idempotent payment endpoint**

Write `POST /api/payments/:booking_id/payment` that:
1. Reads `Idempotency-Key` header (400 if missing)
2. Checks a Redis hash `ikey:{user_id}:{ikey}` for a previous result
3. If found, returns the stored response (200 or 201 based on stored status)
4. If not found, processes the payment, stores `{status, payment_id}` with 24h TTL
5. The whole check-process-store must be atomic (use a Redis lock or Lua script)

---

**Q4. Implement HMAC webhook signature verification**

Write a Flask `before_request` or decorator that:
1. Reads `X-Payment-Signature` header
2. Computes `HMAC-SHA256(secret, raw_request_body)`
3. Uses `hmac.compare_digest` for comparison
4. Returns 401 immediately if the header is missing or invalid
5. Explain why `request.get_data()` must be called before `request.get_json()`

---

**Q5. Implement rate limiting with a sliding window in Redis**

Without using Flask-Limiter, implement `is_rate_limited(user_id, limit, window_seconds)` using Redis sorted sets (ZADD / ZREMRANGEBYSCORE / ZCARD) in a Lua script so the check-and-increment is atomic.

---

**Q6. Implement the outbox dispatcher Celery task**

Write `dispatch_outbox` that:
1. Opens a DB transaction
2. Fetches up to 50 outbox rows with `status='pending'` using `SELECT ... FOR UPDATE SKIP LOCKED`
3. For each row, enqueues the appropriate Celery task (`send_booking_confirmation_email`, etc.)
4. Marks rows as `status='dispatched'` in the same transaction
5. Commits — if the task enqueue fails, rolls back so the row stays `pending`

---

**Q7. Implement a circuit breaker for the Redis cache**

Write a `CircuitBreaker` class with states `CLOSED`, `OPEN`, `HALF_OPEN` that:
- In `CLOSED`: passes all calls through
- After 5 consecutive failures: transitions to `OPEN`, raises exception immediately
- After 30s in `OPEN`: transitions to `HALF_OPEN`, allows one probe call
- If probe succeeds: back to `CLOSED`; if fails: back to `OPEN`
- Thread-safe (gunicorn forks, so use a file or Redis for state, not an in-process variable)

---

**Q8. Write a migration that adds a column safely**

Write an Alembic migration that adds `is_verified BOOLEAN NOT NULL DEFAULT false` to the `users` table with 10 million rows. The migration must:
- Not lock the table for more than a few seconds
- Work in PostgreSQL 14+
- Use `ADD COLUMN ... DEFAULT` correctly (explain why PostgreSQL 11+ handles this without a rewrite)

---

**Q9. Write the autocannon contention test**

Write a Node.js autocannon script that:
- Pre-logs in 10 users (outside autocannon, using `http` module)
- Fires 500 connections, each making exactly 1 `POST /user/treks/1/book` with a unique idempotency key
- Counts how many got 201 vs 409 vs 500
- Fails (exit code 1) if any 500 is returned
- Prints: "N bookings succeeded, M conflicts, K rate-limited, 0 server errors"

---

**Q10. Implement `/metrics` endpoint for Prometheus multiprocess mode**

Rewrite the `/metrics` endpoint so that:
- In multiprocess mode (env `PROMETHEUS_MULTIPROC_DIR` set): aggregates all worker `.db` files AND includes per-process metrics (CPU, memory, FDs)
- In single-process mode: uses the default registry
- Returns `Content-Type: text/plain; version=0.0.4; charset=utf-8`
- Is not counted in HTTP metrics (skipped in `before_request`)

---

## 14. System Design Questions

> *Answer with diagrams if possible. Focus on trade-offs.*

---

**SD1. Scale to 1 million concurrent users**

The current system handles ~4 concurrent requests. Design the changes needed to reach 1 million concurrent users.
- What would you change first? Second? Third?
- Where would the database become the bottleneck? How would you shard it?
- How would you handle session state at that scale?
- Would you keep Celery + Redis? What alternative would you consider?

---

**SD2. Design a global trek booking system**

Trek Together wants to serve users in 5 continents. Design a globally distributed version:
- How do you handle data residency (user data must stay in their continent)?
- How do you prevent double-booking across regions for the same trek?
- How do you handle a region going offline during peak booking?
- What is your read vs write data flow?

---

**SD3. Design the notification system at scale**

Currently emails are sent via Celery + Gmail SMTP. At 10 million users:
- SMTP doesn't scale — what service would you use?
- How would you add push notifications (mobile) and SMS alongside email?
- How would you let users set notification preferences (opt-out of booking reminders but keep confirmation emails)?
- How do you guarantee delivery and handle bounces?

---

**SD4. Design a payment system with idempotency at scale**

The current payment system is a sandbox. Design a real payment gateway integration:
- What are the failure modes between your server calling Stripe and Stripe calling your webhook?
- How do you handle the "charge succeeded but webhook never arrived" case?
- How do you prevent charging a user twice if your server crashes after sending the charge request but before saving the result?
- Design the state machine for a payment (draw it).

---

**SD5. Design zero-downtime deployment**

You need to deploy a new version of the backend without any dropped requests.
- How do you do a rolling deploy with 2 gunicorn instances?
- What if the new version has a database migration that adds a NOT NULL column?
- How would you roll back if the new version causes a 10x increase in 5xx errors?
- What is a blue-green deployment vs a canary deployment? Which would you use here and why?

---

**SD6. Design a real-time seat availability feature**

Users want to see "3 seats left" update live without refreshing.
- How would you push live updates to the browser?
- Compare WebSockets vs Server-Sent Events vs long-polling for this use case.
- How do you handle 10,000 users watching the same trek page simultaneously?
- What happens if the backend restarts — how do clients reconnect?

---

**SD7. Design a trek recommendation engine**

Add a "Recommended for you" section to the user dashboard.
- What signals would you use? (booking history, trek difficulty, season, location)
- How would you store and query these signals efficiently?
- Would you compute recommendations online (at request time) or offline (batch)?
- How do you serve recommendations with <50ms latency at scale?

---

## 15. Production Incident Handling

> *These are real scenarios from this project. Describe your diagnosis process step by step.*

---

**INC1. 100% of requests return 502 Bad Gateway**

You deploy on a Friday afternoon. Within 60 seconds, your alerting fires: 100% 502. The git push happened 2 minutes ago.

- What is your immediate first action?
- List the first 5 things you check and the command for each.
- What is "no live upstreams" in nginx? Name three root causes.
- How do you roll back without docker-compose?

*(Hint: this happened in this project — the fix was `nginx -s reload`)*

---

**INC2. Memory usage growing 10MB/hour, never stops**

Grafana shows `process_resident_memory_bytes` for backend-1 growing linearly. Backend-2 is flat.

- What is a memory leak in a Python process?
- What is the first tool you'd use to diagnose it?
- What gunicorn setting limits the blast radius? (`--max-requests`, `--max-requests-jitter`)
- How would you confirm it's a leak vs legitimate growth?
- What Python objects are most commonly leaked in Flask apps?

---

**INC3. Database connection pool exhausted**

Users start getting 500 errors. Logs show `TimeoutError: QueuePool limit of size 5 overflow 5 reached, connection timed out`.

- What does this error mean exactly?
- How many DB connections are open right now across all workers?
- What is the query to find long-running connections in PostgreSQL?
- What are three possible causes of pool exhaustion?
- How do you fix it without restarting the application?

---

**INC4. Celery tasks silently disappearing**

Bookings are being created (201 responses) but confirmation emails never arrive. The Celery worker shows no errors.

- What are the first 3 places you look?
- What Redis command tells you the current queue depth?
- What is a task that "succeeds" but does nothing? (Hint: wrong SMTP server)
- How do you replay a lost task without creating a duplicate?

---

**INC5. Sudden spike in 429 responses after a new deploy**

After deploying a new feature, the rate limit error rate jumps from 0.1/s to 50/s. No code change touched the rate limiter.

- What else could change the effective rate limit without touching `flask_limiter`?
- If `TRUSTED_PROXY_HOPS` was changed from 1 to 0, what would happen to IP detection?
- How do you identify which endpoint is generating the 429s?

---

**INC6. p99 latency spikes to 30 seconds for 10 minutes then recovers**

No deploy, no config change. The spike happens every day at 3am.

- What scheduled job runs at 3am? (Hint: check `celery_/jobs/daily_reminders.py`)
- How would a CPU-bound Celery task on the same Redis instance affect Flask latency?
- What is Redis `SLOWLOG`? What command shows slow queries?
- How would you isolate the Celery broker from the rate-limiter Redis to prevent this?

---

**INC7. One backend instance healthy, one returning 503**

Grafana shows backend-1 is green, backend-2 is red. Load share shows 100%/0%.

- What is the first command you run on backend-2?
- The error is `RedisError: MISCONF Redis is configured to save RDB snapshots but is currently not able to persist on disk`. What does this mean?
- Is this the broker Redis or the cache Redis? How do you tell from the error?
- What is the immediate mitigation to restore capacity?

---

## 16. Trade-offs & Decision Defence

> *Every architecture decision has trade-offs. Be ready to defend yours and admit what you'd change.*

136. You chose PostgreSQL over MongoDB. What would MongoDB have done better for this use case? What would it have done worse?
137. You chose Celery + Redis over a proper message queue (RabbitMQ, SQS, Kafka). What do you lose? Under what conditions would you switch?
138. You chose cookie-based JWT over token-in-header. What are the security implications for a mobile client? How would you support both?
139. You chose synchronous gunicorn workers. At what traffic level would you switch to async workers? What would be the migration path?
140. You chose a monorepo (backend + frontend together). What problem does this solve? What does it make harder?
141. You chose to store JWT refresh token blacklists in Redis. What is the problem if Redis is unavailable and you fail-open? What if you fail-closed?
142. You chose nginx as the load balancer. At what scale would you replace it? With what?
143. You chose to implement your own outbox dispatcher rather than using a tool like Debezium (CDC). What does Debezium do better? What is the operational cost?
144. The metrics endpoint exposes `process_cpu_seconds_total` per gunicorn worker that serves the `/metrics` request. Is this accurate? Does it represent the CPU of all workers or just one?
145. Rate limits are per IP. A corporate network where 500 employees share one NAT IP would exhaust the login limit in seconds. How would you fix this in production?

---

## 17. Behavioural / Culture Fit

146. Tell me about a time you had to debug an issue you had never seen before. What was your process?
147. The rate-limiting issue (run-all.js exhausting the 10/min budget across scripts) took multiple iterations to fix. Walk me through each attempt and what you learned from each failure.
148. When you discovered that `MAIL_SERVER=smtp.example.com` was a placeholder and emails were silently failing, how did you find the root cause? What would you add to prevent this class of misconfiguration in future?
149. The nginx `no live upstreams` incident — the fix was a single `nginx -s reload`. How do you feel about a production incident with a one-command fix that takes an hour to diagnose? What process change would you make?
150. You have three pending bugs and a feature request from the product team. How do you prioritise? Who do you involve?
151. A junior engineer on your team writes code that works but is not idiomatic and has a subtle race condition. How do you handle the code review?
152. What is the one thing about this project you are least confident about? What would you do to gain confidence?

---

## Quick-Reference Answers Cheatsheet

> *Key numbers and facts to have memorised:*

| Item | Value |
|---|---|
| Gunicorn workers per instance | 2 |
| Backend instances | 2 |
| Total sync workers | **4** |
| DB pool size per worker | 5 + 5 overflow = 10 |
| Total possible DB connections | **40** |
| Redis max connections (broker) | 32 |
| Redis max connections (cache) | 32 |
| nginx worker_connections | **32,768** |
| Login rate limit | 10 / minute / IP |
| Register rate limit | 5 / hour / IP |
| Payment rate limit | 10 / minute / IP |
| JWT access token TTL | 15 minutes |
| JWT refresh token TTL | 7 days |
| Cache TTL jitter | ±20% |
| Cache lock TTL | 30 seconds |
| Redis socket timeout | 1 second |
| SQL lock timeout | 5 seconds |
| SQL statement timeout | 30 seconds |
| Celery email task max retries | 5 |
| Windows default ephemeral ports | 16,384 (49152–65535) |
| Prometheus scrape interval | (check prometheus.yml) |
| Grafana dashboard refresh | 10 seconds |

---

## Final Exam Questions

> *If you can answer these without looking at the code, you are ready.*

1. A user books trek ID 7 at exactly the same millisecond from two different browser tabs. Trace what happens at every layer — nginx, gunicorn, Flask, SQLAlchemy, PostgreSQL. Which one succeeds? Which one gets 409? Could both get 201?

2. The Celery worker crashes. A booking confirmation email is in the outbox table with `status='pending'`. What happens next? When does the email eventually get sent? What if the worker never comes back?

3. You have 5000 concurrent connections hitting `/user/treks`. The first 1,024 get responses in 100ms. The next 500 start timing out. What is happening at each layer of the stack? What single config change would have the biggest impact?

4. Draw a sequence diagram for the complete payment flow: user clicks Pay → frontend POST → nginx → Flask → DB (booking check) → DB (payment record) → Redis (idempotency key store) → Celery (email task enqueue) → HTTP response → Celery (task executes) → SMTP → email delivered.

5. You need to add `last_seen_at TIMESTAMP` to the users table (20M rows) with zero downtime. Write the migration strategy step by step, including what you deploy first, what you deploy second, and how you verify safety at each step.
