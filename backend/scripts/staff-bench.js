'use strict'

/**
 * Staff endpoints benchmark.
 * Covers: dashboard, assigned treks, trek detail, participants,
 *         add/remove slots, change trek status, update participant status.
 *
 * Usage:
 *   node scripts/staff-bench.js
 *   BENCH_URL=http://localhost BENCH_CONNECTIONS=5 node scripts/staff-bench.js
 *
 * Requires: seed_demo_data.py has been run (staff 001–025 and their assigned treks).
 */

const autocannon = require('autocannon')

const BASE_URL = process.env.BENCH_URL || 'http://localhost'
const CONNECTIONS = Number(process.env.BENCH_CONNECTIONS || 5)
const url = new URL(BASE_URL)

const failures = []
let connectionErrors = 0
let connIndex = 0
const stepCounts = new Map()
const stepFails = new Map()

// ── seed staff (001–025) ──────────────────────────────────────────────────────
const STAFF = Array.from({ length: 25 }, (_, i) => ({
  email: `seed_staff_${String(i + 1).padStart(3, '0')}@example.test`,
  password: `Staff@2026-${String(i + 1).padStart(3, '0')}!`,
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
  // 1. Login as a seeded staff member (round-robin)
  {
    method: 'POST', path: '/api/login',
    setupRequest(req, context) {
      const idx = connIndex++ % STAFF.length
      context._cred = STAFF[idx]
      return json(req, { email: context._cred.email, password: context._cred.password })
    },
    onResponse: check('login', 200, (status, body, context) => {
      if (status === 200) {
        const d = parseBody(body)
        context.staffId = d && d.user && d.user.id
      }
    }),
  },

  // 2. Staff dashboard
  {
    method: 'GET', path: '/staff/dashboard',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('dashboard', 200, (status, body, context) => {
      const d = parseBody(body)
      // dashboard returns assigned treks; pick the first assigned trek
      if (d && d.treks && d.treks.length > 0) {
        context.assignedTrekId = d.treks[0].id
        // find a booking if the trek has participants
        if (d.treks[0].bookings && d.treks[0].bookings.length > 0) {
          context.bookingId = d.treks[0].bookings[0].id
        }
      }
    }),
  },

  // 3. Assigned treks list (alias for dashboard)
  {
    method: 'GET', path: '/staff/treks',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('assigned-treks', 200, (status, body, context) => {
      if (!context.assignedTrekId) {
        const d = parseBody(body)
        if (d && d.treks && d.treks.length > 0) context.assignedTrekId = d.treks[0].id
      }
    }),
  },

  // 4. Trek detail (assigned)
  {
    method: 'GET', path: '/staff/treks/0',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}`
      return withAuth(req, context)
    },
    onResponse: check('trek-detail', [200, 403, 404]),
  },

  // 5. Trek participants
  {
    method: 'GET', path: '/staff/treks/0/participants',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/participants`
      return withAuth(req, context)
    },
    onResponse: check('participants', [200, 403, 404], (status, body, context) => {
      if (!context.bookingId) {
        const d = parseBody(body)
        if (d && d.participants && d.participants.length > 0) {
          context.bookingId = d.participants[0].booking_id || d.participants[0].id
        }
      }
    }),
  },

  // 6. Add slots (+2)
  {
    method: 'PATCH', path: '/staff/treks/0/slots',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/slots`
      return withAuth(json(req, { additional_slots: 2 }), context)
    },
    onResponse: check('add-slots', [200, 400, 403, 404]),
  },

  // 7. Add zero slots (validation - should 400)
  {
    method: 'PATCH', path: '/staff/treks/0/slots',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/slots`
      return withAuth(json(req, { additional_slots: -1 }), context)
    },
    onResponse: check('add-slots-negative', 400),
  },

  // 8. Remove 1 slot
  {
    method: 'PATCH', path: '/staff/treks/0/slots/remove',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/slots/remove`
      return withAuth(json(req, { slots_to_remove: 1 }), context)
    },
    onResponse: check('remove-slots', [200, 400, 403, 404]),
  },

  // 9. Remove too many slots (should 400)
  {
    method: 'PATCH', path: '/staff/treks/0/slots/remove',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/slots/remove`
      return withAuth(json(req, { slots_to_remove: 99999 }), context)
    },
    onResponse: check('remove-slots-overflow', 400),
  },

  // 10. Change trek status to closed
  {
    method: 'PATCH', path: '/staff/treks/0/status',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/status`
      return withAuth(json(req, { status: 'closed' }), context)
    },
    onResponse: check('status-closed', [200, 400, 403, 404]),
  },

  // 11. Change trek status back to open
  {
    method: 'PATCH', path: '/staff/treks/0/status',
    setupRequest(req, context) {
      req.path = `/staff/treks/${context.assignedTrekId || 1}/status`
      return withAuth(json(req, { status: 'open' }), context)
    },
    onResponse: check('status-open', [200, 400, 403, 404]),
  },

  // 12. Update participant status (completed)
  {
    method: 'PATCH', path: '/staff/treks/0/participants/0',
    setupRequest(req, context) {
      const trekId = context.assignedTrekId || 1
      const bookingId = context.bookingId || 1
      req.path = `/staff/treks/${trekId}/participants/${bookingId}`
      return withAuth(json(req, { status: 'completed' }), context)
    },
    onResponse: check('participant-completed', [200, 400, 403, 404]),
  },

  // 13. RBAC: staff cannot access admin dashboard
  {
    method: 'GET', path: '/admin/get-admin-dash-data',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('rbac-admin-denied', 403),
  },

  // 14. RBAC: staff cannot access trekker bookings
  {
    method: 'GET', path: '/user/bookings',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('rbac-trekker-denied', 403),
  },

  // 15. Logout
  {
    method: 'POST', path: '/api/logout',
    setupRequest(req, context) { return withAuth(json(req, {}), context) },
    onResponse: check('logout', 200),
  },
]

// ── run ───────────────────────────────────────────────────────────────────────

console.log(`Staff bench: ${url.origin}  connections=${CONNECTIONS}  requests/flow=${requests.length}`)
console.log('Flow: login (round-robin staff 001–025) -> dashboard -> treks -> participants -> slots -> status -> logout\n')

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
