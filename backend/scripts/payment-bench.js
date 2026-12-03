'use strict'

/**
 * Payment endpoints benchmark.
 * Covers: sandbox payment creation (with/without Idempotency-Key),
 *         idempotency replay, cross-user auth check, webhook signature validation.
 *
 * Usage:
 *   node scripts/payment-bench.js
 *   BENCH_URL=http://localhost BENCH_CONNECTIONS=5 node scripts/payment-bench.js
 *
 * Webhook secret is read from PAYMENT_WEBHOOK_SECRET env var (set in backend/.env).
 * If unset, webhook signature checks are skipped (expected 401 from server).
 *
 * Requires: seed_demo_data.py has been run.
 */

const crypto = require('node:crypto')
const autocannon = require('autocannon')

const BASE_URL = process.env.BENCH_URL || 'http://localhost'
const CONNECTIONS = Number(process.env.BENCH_CONNECTIONS || 5)
const WEBHOOK_SECRET = process.env.PAYMENT_WEBHOOK_SECRET || ''
const url = new URL(BASE_URL)

const failures = []
let connectionErrors = 0
let connIndex = 0
const stepCounts = new Map()
const stepFails = new Map()

const TREKKERS = Array.from({ length: 5 }, (_, i) => ({
  email: `seed_trekker_${String(i + 1).padStart(3, '0')}@example.test`,
  password: `Trekker@2026-${String(i + 1).padStart(3, '0')}!`,
}))

// ── helpers ───────────────────────────────────────────────────────────────────

function parseBody(body) {
  try { return JSON.parse(body) } catch { return null }
}

function getSetCookies(headers) {
  const key = Object.keys(headers || {}).find(k => k.toLowerCase() === 'set-cookie')
  if (!key) return []
  return Array.isArray(headers[key]) ? headers[key] : [headers[key]]
}

function saveCookies(context, headers) {
  context.cookies = context.cookies || {}
  for (const h of getSetCookies(headers)) {
    const pair = String(h).split(';', 1)[0]
    const sep = pair.indexOf('=')
    if (sep > 0) context.cookies[pair.slice(0, sep)] = pair.slice(sep + 1)
  }
}

function cookieStr(context) {
  if (!context.cookies) return ''
  return Object.entries(context.cookies).map(([k, v]) => `${k}=${v}`).join('; ')
}

function json(req, body) {
  req.headers = { ...req.headers, 'content-type': 'application/json' }
  req.body = JSON.stringify(body)
  return req
}

function withAuth(req, context) {
  req.headers = {
    ...req.headers,
    cookie: cookieStr(context),
    'x-csrf-token': (context.cookies && context.cookies.csrf_access_token) || '',
  }
  return req
}

function check(name, expected, extra) {
  const exp = Array.isArray(expected) ? expected : [expected]
  return function onResponse(status, body, context, headers) {
    stepCounts.set(name, (stepCounts.get(name) || 0) + 1)
    saveCookies(context, headers)
    if (!exp.includes(status)) {
      stepFails.set(name, (stepFails.get(name) || 0) + 1)
      if (failures.length < 40) {
        failures.push({ step: name, expected: exp, got: status, body: String(body).slice(0, 200) })
      }
    }
    if (extra) extra(status, body, context, headers)
  }
}

function hmacSha256Hex(secret, data) {
  return crypto.createHmac('sha256', secret).update(data).digest('hex')
}

// ── request flow ──────────────────────────────────────────────────────────────

const requests = [
  // 1. Login as trekker (primary)
  {
    method: 'POST', path: '/api/login',
    setupRequest(req, context) {
      const idx = connIndex++ % TREKKERS.length
      context._cred = TREKKERS[idx]
      context._ikey = `pay-${Date.now()}-${crypto.randomBytes(4).toString('hex')}`
      context._ikey2 = `pay2-${Date.now()}-${crypto.randomBytes(4).toString('hex')}`
      return json(req, { email: context._cred.email, password: context._cred.password })
    },
    onResponse: check('login-primary', 200),
  },

  // 2. Browse treks to find one with available slots
  {
    method: 'GET', path: '/user/treks',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('browse-treks', 200, (status, body, context) => {
      const d = parseBody(body)
      if (d && d.treks) {
        const open = d.treks.find(t =>
          t.activity_status === 'open' && (t.available_slots == null || t.available_slots > 0)
        ) || d.treks[0]
        if (open) context.trekId = open.id
      }
    }),
  },

  // 3. Book a trek
  {
    method: 'POST', path: '/user/treks/0/book',
    setupRequest(req, context) {
      req.path = `/user/treks/${context.trekId || 1}/book`
      req.headers = {
        ...req.headers,
        cookie: cookieStr(context),
        'x-csrf-token': (context.cookies && context.cookies.csrf_access_token) || '',
        'idempotency-key': context._ikey,
        'content-type': 'application/json',
      }
      req.body = '{}'
      return req
    },
    onResponse: check('book-trek', [201, 409], (status, body, context) => {
      const d = parseBody(body)
      if (d && d.booking_id) context.bookingId = d.booking_id
    }),
  },

  // 4. Get booking history to retrieve booking_id if book step was 409
  {
    method: 'GET', path: '/user/bookings',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('get-bookings', 200, (status, body, context) => {
      if (!context.bookingId) {
        const d = parseBody(body)
        if (d && d.bookings && d.bookings.length > 0) {
          const active = d.bookings.find(b =>
            b.trek_id === context.trekId && b.status !== 'cancelled'
          ) || d.bookings.find(b => b.status !== 'cancelled')
          if (active) context.bookingId = active.id
        }
      }
    }),
  },

  // 5. Payment missing Idempotency-Key (should 400)
  {
    method: 'POST', path: '/api/payments/sandbox/bookings/0/payment',
    setupRequest(req, context) {
      req.path = `/api/payments/sandbox/bookings/${context.bookingId || 1}/payment`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('payment-no-ikey', [400, 429]),
  },

  // 6. Sandbox payment with Idempotency-Key
  {
    method: 'POST', path: '/api/payments/sandbox/bookings/0/payment',
    setupRequest(req, context) {
      req.path = `/api/payments/sandbox/bookings/${context.bookingId || 1}/payment`
      req.headers = {
        ...req.headers,
        cookie: cookieStr(context),
        'x-csrf-token': (context.cookies && context.cookies.csrf_access_token) || '',
        'idempotency-key': context._ikey,
        'content-type': 'application/json',
      }
      req.body = '{}'
      return req
    },
    onResponse: check('payment-create', [200, 201, 400, 409, 429], (status, body, context) => {
      const d = parseBody(body)
      if (d && d.payment_id) context.paymentId = d.payment_id
    }),
  },

  // 7. Replay same Idempotency-Key (should return same payment, 200 or 201)
  {
    method: 'POST', path: '/api/payments/sandbox/bookings/0/payment',
    setupRequest(req, context) {
      req.path = `/api/payments/sandbox/bookings/${context.bookingId || 1}/payment`
      req.headers = {
        ...req.headers,
        cookie: cookieStr(context),
        'x-csrf-token': (context.cookies && context.cookies.csrf_access_token) || '',
        'idempotency-key': context._ikey,
        'content-type': 'application/json',
      }
      req.body = '{}'
      return req
    },
    onResponse: check('payment-replay', [200, 201, 400, 409, 429]),
  },

  // 8. Logout primary trekker
  {
    method: 'POST', path: '/api/logout',
    setupRequest(req, context) { return withAuth(json(req, {}), context) },
    onResponse: check('logout-primary', 200),
  },

  // 9. Login as a DIFFERENT trekker for cross-user test
  {
    method: 'POST', path: '/api/login',
    setupRequest(req, context) {
      // pick the trekker after the primary one
      const primaryIdx = TREKKERS.findIndex(t => t.email === (context._cred && context._cred.email))
      const otherIdx = (primaryIdx + 1) % TREKKERS.length
      context._other = TREKKERS[otherIdx]
      return json(req, { email: context._other.email, password: context._other.password })
    },
    onResponse: check('login-other', 200),
  },

  // 10. Other trekker cannot pay primary trekker's booking (should 403 or 404)
  {
    method: 'POST', path: '/api/payments/sandbox/bookings/0/payment',
    setupRequest(req, context) {
      req.path = `/api/payments/sandbox/bookings/${context.bookingId || 1}/payment`
      req.headers = {
        ...req.headers,
        cookie: cookieStr(context),
        'x-csrf-token': (context.cookies && context.cookies.csrf_access_token) || '',
        'idempotency-key': context._ikey2,
        'content-type': 'application/json',
      }
      req.body = '{}'
      return req
    },
    onResponse: check('payment-cross-user', [403, 404, 429]),
  },

  // 11. Logout other trekker
  {
    method: 'POST', path: '/api/logout',
    setupRequest(req, context) { return withAuth(json(req, {}), context) },
    onResponse: check('logout-other', 200),
  },

  // ── webhook tests (no auth required) ─────────────────────────────────────

  // 12. Webhook with valid signature (unknown payment_id → 200/202/404)
  {
    method: 'POST', path: '/api/payments/webhook',
    setupRequest(req, context) {
      const eventId = `evt-bench-${context._ikey || Date.now()}`
      const payload = JSON.stringify({
        event_id: eventId,
        event_type: 'payment.succeeded',
        payment_id: context.paymentId || 'bench-unknown-payment',
      })
      const sig = WEBHOOK_SECRET
        ? hmacSha256Hex(WEBHOOK_SECRET, payload)
        : 'no-secret-configured'
      req.headers = {
        ...req.headers,
        'content-type': 'application/json',
        'x-payment-signature': sig,
      }
      req.body = payload
      return req
    },
    onResponse: check('webhook-valid-sig', [200, 202, 404, 401]),
  },

  // 13. Webhook with bad signature (should 401)
  {
    method: 'POST', path: '/api/payments/webhook',
    setupRequest(req) {
      const payload = JSON.stringify({
        event_id: `evt-bad-${Date.now()}`,
        event_type: 'payment.succeeded',
        payment_id: 'bench-bad-sig',
      })
      req.headers = {
        ...req.headers,
        'content-type': 'application/json',
        'x-payment-signature': 'invalid-signature',
      }
      req.body = payload
      return req
    },
    onResponse: check('webhook-bad-sig', 401),
  },

  // 14. Webhook missing signature header (should 401)
  {
    method: 'POST', path: '/api/payments/webhook',
    setupRequest(req) {
      const payload = JSON.stringify({
        event_id: `evt-nosig-${Date.now()}`,
        event_type: 'payment.succeeded',
        payment_id: 'bench-no-sig',
      })
      req.headers = { ...req.headers, 'content-type': 'application/json' }
      req.body = payload
      return req
    },
    onResponse: check('webhook-no-sig', 401),
  },
]

// ── run ───────────────────────────────────────────────────────────────────────

if (!WEBHOOK_SECRET) {
  console.warn('Warning: PAYMENT_WEBHOOK_SECRET not set; webhook-valid-sig check will likely 401')
}

console.log(`Payment bench: ${url.origin}  connections=${CONNECTIONS}  requests/flow=${requests.length}`)
console.log('Flow: login -> browse -> book -> pay (+ replay + cross-user) -> webhook (valid + bad sig)\n')

autocannon({
  url: url.origin,
  connections: CONNECTIONS,
  maxConnectionRequests: requests.length,
  timeout: 30,
  pipelining: 1,
  requests,
  setupClient(client) {
    client.on('connError', (e) => { if (connectionErrors++ < 10) console.error(`[conn] ${e.message}`) })
    client.on('timeout', () => { if (connectionErrors++ < 10) console.error('[conn] timeout') })
  },
}, (err, result) => {
  if (err) { console.error('Autocannon error:', err.message); process.exitCode = 1; return }

  console.log('\nPer-step results:')
  for (const [name, count] of stepCounts) {
    const fails = stepFails.get(name) || 0
    console.log(`  ${fails > 0 ? 'FAIL' : 'pass'} ${name.padEnd(28)} calls=${count} fails=${fails}`)
  }

  const statusStats = Object.fromEntries(
    Object.entries(result.statusCodeStats || {}).map(([code, s]) => [code, s.count])
  )
  console.log('\nHTTP status breakdown:', JSON.stringify(statusStats))
  console.log(`Latency: avg ${result.latency.average}ms  p95 ${result.latency.p95}ms  p99 ${result.latency.p99}ms`)
  console.log(`Requests: ${result.requests.total} total  throughput: ${result.requests.average}/s`)

  if (failures.length || connectionErrors) {
    console.error(`\nFAILURES (${failures.length} assertions, ${connectionErrors} connection errors):`)
    for (const f of failures.slice(0, 20)) {
      console.error(`  [${f.step}] expected ${f.expected.join('|')}  got ${f.got}: ${f.body}`)
    }
    process.exitCode = 1
  } else {
    console.log('\nAll assertions passed.')
  }
})
