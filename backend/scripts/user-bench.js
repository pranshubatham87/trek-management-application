'use strict'

/**
 * User / trekker endpoints benchmark.
 * Covers: dashboard, browse (plain + filters), book, booking history,
 *         booking export, profile get/update, simulate-payment, cancel.
 *
 * Usage:
 *   node scripts/user-bench.js
 *   BENCH_URL=http://localhost BENCH_CONNECTIONS=5 node scripts/user-bench.js
 *
 * Requires: seed_demo_data.py has been run.
 * Each connection round-robins across the 5 seeded trekkers.
 */

const crypto = require('node:crypto')
const autocannon = require('autocannon')

const BASE_URL = process.env.BENCH_URL || 'http://localhost'
const CONNECTIONS = Number(process.env.BENCH_CONNECTIONS || 5)
const url = new URL(BASE_URL)

const failures = []
let connectionErrors = 0
let connIndex = 0
const stepCounts = new Map()
const stepFails = new Map()

// ── trekker seed credentials (from seed_demo_data.py) ────────────────────────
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

// ── request flow ──────────────────────────────────────────────────────────────

const requests = [
  // 1. Login as a seeded trekker (round-robin)
  {
    method: 'POST', path: '/api/login',
    setupRequest(req, context) {
      const idx = connIndex++ % TREKKERS.length
      context._cred = TREKKERS[idx]
      context._ikey = `ubench-${Date.now()}-${crypto.randomBytes(4).toString('hex')}`
      return json(req, { email: context._cred.email, password: context._cred.password })
    },
    onResponse: check('login', 200, (status, body, context) => {
      if (status === 200) {
        const d = parseBody(body)
        context.userId = d && d.user && d.user.id
      }
    }),
  },

  // 2. Dashboard
  {
    method: 'GET', path: '/user/dashboard',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('dashboard', 200),
  },

  // 3. Browse treks (all)
  {
    method: 'GET', path: '/user/treks',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('browse-all', 200, (status, body, context) => {
      const d = parseBody(body)
      if (d && d.treks && d.treks.length > 0) {
        // prefer an open trek with available slots
        const open = d.treks.find(t =>
          t.activity_status === 'open' && (t.available_slots == null || t.available_slots > 0)
        ) || d.treks[0]
        context.trekId = open.id
      }
    }),
  },

  // 4. Browse by location filter
  {
    method: 'GET', path: '/user/treks?location=Silver%20Lake',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('browse-location', 200),
  },

  // 5. Browse by difficulty filter
  {
    method: 'GET', path: '/user/treks?difficulty=Easy',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('browse-difficulty', 200),
  },

  // 6. Browse by duration filter
  {
    method: 'GET', path: '/user/treks?min_duration=2&max_duration=5',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('browse-duration', 200),
  },

  // 7. Browse by search query
  {
    method: 'GET', path: '/user/treks?q=Alpine',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('browse-search', 200),
  },

  // 8. Book trek with Idempotency-Key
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
    onResponse: check('book-trek', [201, 409, 429], (status, body, context) => {
      const d = parseBody(body)
      if ((status === 201 || status === 200) && d && d.booking_id) {
        context.bookingId = d.booking_id
      }
    }),
  },

  // 9. Replay same Idempotency-Key (should return 200 or 201, same booking)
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
    onResponse: check('book-idempotent-replay', [200, 201, 409, 429]),
  },

  // 10. Book without Idempotency-Key (duplicate attempt, should 409)
  {
    method: 'POST', path: '/user/treks/0/book',
    setupRequest(req, context) {
      req.path = `/user/treks/${context.trekId || 1}/book`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('book-duplicate', [201, 409, 429]),
  },

  // 11. Booking history
  {
    method: 'GET', path: '/user/bookings',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('booking-history', 200, (status, body, context) => {
      if (!context.bookingId) {
        // pick an existing booking if the book step was rejected
        const d = parseBody(body)
        if (d && d.bookings && d.bookings.length > 0) {
          const active = d.bookings.find(b => b.status === 'confirmed' || b.status === 'pending')
          if (active) context.bookingId = active.id
        }
      }
    }),
  },

  // 12. Queue booking export
  {
    method: 'GET', path: '/user/bookings/export',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('export-queue', [200, 202, 503], (status, body, context) => {
      const d = parseBody(body)
      if (d && d.job_id) context.exportJobId = d.job_id
    }),
  },

  // 13. Poll export job status
  {
    method: 'GET', path: '/user/bookings/export/unknown',
    setupRequest(req, context) {
      req.path = `/user/bookings/export/${context.exportJobId || 'unknown'}`
      return withAuth(req, context)
    },
    onResponse: check('export-status', [200, 404]),
  },

  // 14. Get profile
  {
    method: 'GET', path: '/user/profile',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('profile-get', 200),
  },

  // 15. Update profile
  {
    method: 'PATCH', path: '/user/profile',
    setupRequest(req, context) {
      return withAuth(json(req, { fullname: 'Bench Trekker Updated' }), context)
    },
    onResponse: check('profile-update', 200),
  },

  // 16. Simulate payment on booking (legacy endpoint)
  {
    method: 'POST', path: '/user/bookings/0/simulate-payment',
    setupRequest(req, context) {
      req.path = `/user/bookings/${context.bookingId || 1}/simulate-payment`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('simulate-payment', [200, 400, 404, 409]),
  },

  // 17. Cancel booking
  {
    method: 'POST', path: '/user/bookings/0/cancel',
    setupRequest(req, context) {
      req.path = `/user/bookings/${context.bookingId || 1}/cancel`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('cancel-booking', [200, 400, 404, 409]),
  },

  // 18. Logout
  {
    method: 'POST', path: '/api/logout',
    setupRequest(req, context) { return withAuth(json(req, {}), context) },
    onResponse: check('logout', 200),
  },

  // 19. Revoked token rejected
  {
    method: 'GET', path: '/user/dashboard',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('revoked-access', 401),
  },
]

// ── run ───────────────────────────────────────────────────────────────────────

console.log(`User bench: ${url.origin}  connections=${CONNECTIONS}  requests/flow=${requests.length}`)
console.log('Flow: login (round-robin trekkers) -> browse (all+filters) -> book -> history -> export -> profile -> cancel -> logout\n')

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
