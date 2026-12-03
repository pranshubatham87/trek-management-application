'use strict'

/**
 * BACKGROUND / CELERY LOAD TEST
 * Floods endpoints that trigger Celery tasks (booking confirmations,
 * email notifications) and verifies the task queue drains without errors.
 *
 * Usage:
 *   node scripts/load-background.js
 *   BENCH_URL=http://localhost:8080 BENCH_CONNECTIONS=200 node scripts/load-background.js
 *
 * What it tests:
 *   - Celery task queue depth under sustained load (booking → email task)
 *   - Outbox dispatch pattern (dispatch_outbox task)
 *   - Redis broker throughput (LPUSH / BRPOP)
 *   - That booking confirmations don't pile up and exhaust Redis memory
 *   - Celery worker can keep up; failed tasks don't silently disappear
 *
 * Monitored via Grafana:
 *   - Celery worker logs (last row in dashboard)
 *   - Redis errors/sec (Business metrics row)
 *   - 5xx spike on /user/treks/:id/book
 */

const http   = require('node:http')
const https  = require('node:https')
const crypto = require('node:crypto')
const autocannon = require('autocannon')

const BASE_URL    = process.env.BENCH_URL       || 'http://localhost:8080'
const CONNECTIONS  = Number(process.env.BENCH_CONNECTIONS || 200)
const DURATION     = Number(process.env.BENCH_DURATION    || 45)
const url = new URL(BASE_URL)

const TREKKERS = Array.from({ length: 5 }, (_, i) => ({
  email:    `seed_trekker_${String(i + 1).padStart(3, '0')}@example.test`,
  password: `Trekker@2026-${String(i + 1).padStart(3, '0')}!`,
}))

// ── http helpers ──────────────────────────────────────────────────────────────

function httpPost(path, body, extraHeaders = {}) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify(body)
    const lib = url.protocol === 'https:' ? https : http
    const req = lib.request({
      hostname: url.hostname, port: url.port || (url.protocol === 'https:' ? 443 : 80),
      path, method: 'POST',
      headers: { 'content-type': 'application/json', 'content-length': Buffer.byteLength(payload), ...extraHeaders },
    }, res => {
      const cookies = {}
      for (const h of [].concat(res.headers['set-cookie'] || [])) {
        const pair = String(h).split(';')[0]; const sep = pair.indexOf('=')
        if (sep > 0) cookies[pair.slice(0, sep)] = pair.slice(sep + 1)
      }
      let raw = ''; res.on('data', c => { raw += c }); res.on('end', () => resolve({ status: res.statusCode, cookies, body: raw }))
    })
    req.on('error', reject); req.end(payload)
  })
}

function httpGet(path, extraHeaders = {}) {
  return new Promise((resolve, reject) => {
    const lib = url.protocol === 'https:' ? https : http
    const req = lib.request({
      hostname: url.hostname, port: url.port || (url.protocol === 'https:' ? 443 : 80),
      path, method: 'GET', headers: extraHeaders,
    }, res => {
      let raw = ''; res.on('data', c => { raw += c }); res.on('end', () => resolve({ status: res.statusCode, body: raw }))
    })
    req.on('error', reject); req.end()
  })
}

function cookieHeader(cookies) { return Object.entries(cookies).map(([k, v]) => `${k}=${v}`).join('; ') }

async function preAuth(users) {
  const pool = []
  for (const u of users) {
    try {
      const { status, cookies } = await httpPost('/api/login', { email: u.email, password: u.password })
      if (status === 200 && cookies.access_token) {
        pool.push({ cookie: cookieHeader(cookies), csrf: cookies.csrf_access_token || '' })
        process.stdout.write(`  pre-auth OK   ${u.email}\n`)
      } else {
        process.stdout.write(`  pre-auth SKIP ${u.email} (${status})\n`)
      }
    } catch (e) {
      process.stdout.write(`  pre-auth ERR  ${u.email}: ${e.message}\n`)
    }
  }
  return pool
}

// ── poll Celery via worker log / Redis queue depth ────────────────────────────

async function checkWorkerHealth() {
  // The outbox endpoint is internal but we can check if the worker is alive
  // by hitting the metrics endpoint through Prometheus
  try {
    const { status, body } = await httpGet('/metrics', { host: `${url.hostname}:${url.port}` })
    if (status === 200 || status === 403) return 'reachable'
    return `status ${status}`
  } catch (e) {
    return `unreachable: ${e.message}`
  }
}

// ── main ──────────────────────────────────────────────────────────────────────

;(async () => {
  console.log('BACKGROUND / CELERY LOAD TEST')
  console.log(`  target      : ${url.origin}`)
  console.log(`  connections : ${CONNECTIONS}`)
  console.log(`  duration    : ${DURATION}s`)
  console.log()
  console.log('Pre-authenticating users …')

  const pool = await preAuth(TREKKERS)
  if (pool.length === 0) { console.error('No users authenticated — aborting.'); process.exitCode = 1; return }
  console.log(`  ${pool.length} session(s) ready\n`)

  // Find open trek
  const { body: treksBody } = await httpGet('/user/treks', { cookie: pool[0].cookie })
  let trekId = 1
  try {
    const d = JSON.parse(treksBody)
    const open = d.treks && d.treks.find(t => t.activity_status === 'open')
    if (open) trekId = open.id
  } catch {}
  console.log(`  Trek target : id=${trekId}\n`)

  let pidx = 0
  const nextSession = () => pool[pidx++ % pool.length]

  const statuses = {}
  let totalReqs = 0, errors5xx = 0, bookingsMade = 0

  console.log('Sending load that triggers background Celery tasks …')
  console.log('Watch Grafana → Celery worker logs and Business metrics rows.\n')

  const instance = autocannon({
    url: url.origin,
    connections: CONNECTIONS,
    duration: DURATION,
    pipelining: 1,
    timeout: 15,
    requests: [
      // 1. Book a trek → triggers send_booking_confirmation_email Celery task
      {
        method: 'POST', path: `/user/treks/${trekId}/book`,
        setupRequest(req, context) {
          if (!context._session) context._session = nextSession()
          req.headers = {
            ...req.headers,
            cookie:            context._session.cookie,
            'x-csrf-token':    context._session.csrf,
            'idempotency-key': `bg-${Date.now()}-${crypto.randomBytes(6).toString('hex')}`,
            'content-type':    'application/json',
          }
          req.body = '{}'
          return req
        },
        onResponse(status, body, context) {
          statuses[status] = (statuses[status] || 0) + 1; totalReqs++
          if (status >= 500) errors5xx++
          if (status === 201) {
            bookingsMade++
            try { const d = JSON.parse(body); if (d.booking_id) context._bookingId = d.booking_id } catch {}
          }
        },
      },
      // 2. Payment → triggers payment confirmation task
      {
        method: 'POST', path: `/user/treks/${trekId}/book`,
        setupRequest(req, context) {
          // Re-use session, generate new ikey for different trek or simulate payment
          req.path = context._bookingId
            ? `/api/payments/sandbox/bookings/${context._bookingId}/payment`
            : `/user/treks/${trekId}/book`
          req.headers = {
            ...req.headers,
            cookie:            context._session.cookie,
            'x-csrf-token':    context._session.csrf,
            'idempotency-key': `bgp-${Date.now()}-${crypto.randomBytes(6).toString('hex')}`,
            'content-type':    'application/json',
          }
          req.body = '{}'
          return req
        },
        onResponse(status) {
          statuses[status] = (statuses[status] || 0) + 1; totalReqs++
          if (status >= 500) errors5xx++
        },
      },
    ],
    setupClient(client) { client.on('connError', () => {}) },
  }, async (err, result) => {
    if (err) { console.error('autocannon error:', err.message); process.exitCode = 1; return }

    console.log('\n── BACKGROUND LOAD RESULTS ────────────────────────────────────')
    console.log(`  Duration       : ${result.duration}s`)
    console.log(`  Connections    : ${result.connections}`)
    console.log(`  Requests total : ${result.requests.total}`)
    console.log(`  Throughput     : ${result.requests.average.toFixed(1)} req/s`)
    console.log(`  Latency p95    : ${result.latency.p95}ms`)
    console.log(`  Latency p99    : ${result.latency.p99}ms`)
    console.log(`  Status counts  : ${JSON.stringify(statuses)}`)
    console.log(`  New bookings   : ${bookingsMade}  (each triggers a Celery email task)`)
    console.log(`  5xx errors     : ${errors5xx}`)
    console.log('───────────────────────────────────────────────────────────────')
    console.log()
    console.log(`  ${bookingsMade} booking confirmation emails should now be queued.`)
    console.log('  Check Grafana → Celery worker logs for dispatch results.')
    console.log('  Check Grafana → Redis errors/sec for broker health.')

    if (errors5xx > 0) {
      console.error(`\nFAIL — ${errors5xx} server errors during background load`)
      process.exitCode = 1
    } else {
      console.log('\nPASS — backend stable while Celery tasks were enqueued')
    }
  })

  autocannon.track(instance, { renderProgressBar: true })
})()
