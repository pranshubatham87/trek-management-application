'use strict'

/**
 * Admin endpoints benchmark.
 * Covers every admin route: dashboard, user CRUD, staff CRUD, trek CRUD,
 * bookings, search, blacklist/activate/deactivate, staff assignment.
 *
 * Usage:
 *   node scripts/admin-bench.js
 *   BENCH_URL=http://localhost BENCH_CONNECTIONS=10 node scripts/admin-bench.js
 *
 * Requires: seed_demo_data.py has been run against the target database.
 */

const crypto = require('node:crypto')
const autocannon = require('autocannon')

const BASE_URL = process.env.BENCH_URL || 'http://localhost'
const CONNECTIONS = Number(process.env.BENCH_CONNECTIONS || 5)
const url = new URL(BASE_URL)

const failures = []
let flowNumber = 0
let connectionErrors = 0
const stepCounts = new Map()
const stepFails = new Map()

// ── helpers ──────────────────────────────────────────────────────────────────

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

function check(name, expected) {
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
  }
}

function withCheck(name, expected, extra) {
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

function randPhone() {
  return `+1${String(crypto.randomInt(1000000000, 9999999999))}`
}

// ── request flow (runs once per connection) ──────────────────────────────────

const requests = [
  // 1. Login as admin
  {
    method: 'POST', path: '/api/login',
    setupRequest(req, context) {
      context._id = `a${Date.now()}${++flowNumber}${crypto.randomBytes(3).toString('hex')}`
      return json(req, { email: 'seed.admin@example.test', password: 'Admin@2026!' })
    },
    onResponse: withCheck('login', 200, (status, body, context) => {
      if (status === 200) {
        const d = parseBody(body)
        context.adminId = d && d.user && d.user.id
      }
    }),
  },

  // ── read endpoints (safe to load-test) ───────────────────────────────────

  // 2. Admin dashboard
  {
    method: 'GET', path: '/admin/get-admin-dash-data',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('dashboard', 200),
  },

  // 3. Refresh dashboard cache
  {
    method: 'POST', path: '/admin/refresh-dashboard-cache',
    setupRequest(req, context) { return withAuth(json(req, {}), context) },
    onResponse: check('refresh-cache', 200),
  },

  // 4. List all users
  {
    method: 'GET', path: '/admin/get-user',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: withCheck('list-users', 200, (status, body, context) => {
      const d = parseBody(body)
      if (d && d.users && d.users.length > 0) {
        const trekker = d.users.find(u => u.role === 'trekker') || d.users[0]
        context.existingUserId = trekker.id
      }
    }),
  },

  // 5. Single user
  {
    method: 'GET', path: '/admin/single-user/0',
    setupRequest(req, context) {
      req.path = `/admin/single-user/${context.existingUserId || 1}`
      return withAuth(req, context)
    },
    onResponse: check('single-user', [200, 400, 404]),
  },

  // 6. List all staff
  {
    method: 'GET', path: '/admin/get-all-staff',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: withCheck('list-staff', 200, (status, body, context) => {
      const d = parseBody(body)
      if (d && d.staff && d.staff.length > 0) context.existingStaffId = d.staff[0].id
    }),
  },

  // 7. Single staff
  {
    method: 'GET', path: '/admin/get-staff/0',
    setupRequest(req, context) {
      req.path = `/admin/get-staff/${context.existingStaffId || 1}`
      return withAuth(req, context)
    },
    onResponse: check('single-staff', [200, 404]),
  },

  // 8. List all treks
  {
    method: 'GET', path: '/admin/treks',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: withCheck('list-treks', 200, (status, body, context) => {
      const d = parseBody(body)
      if (d && d.treks && d.treks.length > 0) {
        context.existingTrekId = d.treks[0].id
      }
    }),
  },

  // 9. List all bookings
  {
    method: 'GET', path: '/admin/bookings',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: withCheck('list-bookings', 200, (status, body, context) => {
      const d = parseBody(body)
      if (d && d.bookings && d.bookings.length > 0) {
        context.existingBookingId = d.bookings[0].id
      }
    }),
  },

  // 10. Search
  {
    method: 'GET', path: '/admin/search?q=seed',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('search', 200),
  },

  // 11. Search with type filter
  {
    method: 'GET', path: '/admin/search?q=seed&type=users',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('search-typed', 200),
  },

  // 12. Search missing q (should 400)
  {
    method: 'GET', path: '/admin/search',
    setupRequest(req, context) { return withAuth(req, context) },
    onResponse: check('search-no-q', 400),
  },

  // ── write endpoints (unique data per flow) ────────────────────────────────

  // 13. Add user
  {
    method: 'POST', path: '/admin/add-user',
    setupRequest(req, context) {
      return withAuth(json(req, {
        username: `buser_${context._id}`,
        fullname: 'Bench User',
        email: `buser_${context._id}@example.test`,
        password: 'Bench@2026!',
        contact_no: randPhone(),
      }), context)
    },
    onResponse: withCheck('add-user', [201, 503], (status, body, context) => {
      if (status === 201) {
        const d = parseBody(body)
        if (d && d.user_id) context.newUserId = d.user_id
      }
    }),
  },

  // 14. Update user
  {
    method: 'PATCH', path: '/admin/update-user/0',
    setupRequest(req, context) {
      req.path = `/admin/update-user/${context.newUserId || 1}`
      return withAuth(json(req, { fullname: 'Bench User Updated' }), context)
    },
    onResponse: check('update-user', [200, 404]),
  },

  // 15. Deactivate user
  {
    method: 'POST', path: '/admin/users/0/deactivate',
    setupRequest(req, context) {
      req.path = `/admin/users/${context.newUserId || 1}/deactivate`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('deactivate-user', [200, 404]),
  },

  // 16. Activate user
  {
    method: 'POST', path: '/admin/users/0/activate',
    setupRequest(req, context) {
      req.path = `/admin/users/${context.newUserId || 1}/activate`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('activate-user', [200, 404]),
  },

  // 17. Blacklist user
  {
    method: 'POST', path: '/admin/users/0/blacklist',
    setupRequest(req, context) {
      req.path = `/admin/users/${context.newUserId || 1}/blacklist`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('blacklist-user', [200, 404]),
  },

  // 18. Unblacklist user
  {
    method: 'POST', path: '/admin/users/0/unblacklist',
    setupRequest(req, context) {
      req.path = `/admin/users/${context.newUserId || 1}/unblacklist`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('unblacklist-user', [200, 404]),
  },

  // 19. Add staff
  {
    method: 'POST', path: '/admin/add-staff',
    setupRequest(req, context) {
      return withAuth(json(req, {
        username: `bstaff_${context._id}`,
        fullname: 'Bench Staff',
        email: `bstaff_${context._id}@example.test`,
        password: 'BStaff@2026!',
        contact_no: randPhone(),
      }), context)
    },
    onResponse: withCheck('add-staff', 201, (status, body, context) => {
      if (status === 201) {
        const d = parseBody(body)
        if (d && d.user_id) context.newStaffId = d.user_id
      }
    }),
  },

  // 20. Update staff
  {
    method: 'PATCH', path: '/admin/update-staff/0',
    setupRequest(req, context) {
      req.path = `/admin/update-staff/${context.newStaffId || 1}`
      return withAuth(json(req, { fullname: 'Bench Staff Updated' }), context)
    },
    onResponse: check('update-staff', [200, 404]),
  },

  // 21. Approve staff
  {
    method: 'POST', path: '/admin/approve-staff/0',
    setupRequest(req, context) {
      req.path = `/admin/approve-staff/${context.newStaffId || 1}`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('approve-staff', [200, 404, 409]),
  },

  // 22. Create trek
  {
    method: 'POST', path: '/admin/treks',
    setupRequest(req, context) {
      return withAuth(json(req, {
        trek_name: `Bench Trek ${context._id}`,
        location: 'Bench Ridge',
        difficulty: 'Easy',
        duration_days: 2,
        total_slots: 10,
        start_date: '2028-06-01',
        end_date: '2028-06-02',
        description: 'Created by admin-bench.js',
      }), context)
    },
    onResponse: withCheck('create-trek', 201, (status, body, context) => {
      if (status === 201) {
        const d = parseBody(body)
        if (d && d.trek_id) context.newTrekId = d.trek_id
      }
    }),
  },

  // 23. Create trek - bad dates (validation check)
  {
    method: 'POST', path: '/admin/treks',
    setupRequest(req, context) {
      return withAuth(json(req, {
        trek_name: `Bad Dates ${context._id}`,
        location: 'Nowhere',
        difficulty: 'Easy',
        duration_days: 2,
        total_slots: 5,
        start_date: '2028-06-05',
        end_date: '2028-06-01',
        description: 'Should be rejected',
      }), context)
    },
    onResponse: check('create-trek-bad-dates', 400),
  },

  // 24. Update trek
  {
    method: 'PUT', path: '/admin/treks/0',
    setupRequest(req, context) {
      req.path = `/admin/treks/${context.newTrekId || context.existingTrekId || 1}`
      return withAuth(json(req, { description: 'Updated by admin-bench.js' }), context)
    },
    onResponse: check('update-trek', [200, 404]),
  },

  // 25. Approve trek
  {
    method: 'POST', path: '/admin/treks/0/approve',
    setupRequest(req, context) {
      req.path = `/admin/treks/${context.newTrekId || context.existingTrekId || 1}/approve`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('approve-trek', [200, 404, 409]),
  },

  // 26. Assign staff to trek
  {
    method: 'PUT', path: '/admin/treks/0/staff/0',
    setupRequest(req, context) {
      const trekId = context.newTrekId || context.existingTrekId || 1
      const staffId = context.newStaffId || context.existingStaffId || 1
      req.path = `/admin/treks/${trekId}/staff/${staffId}`
      return withAuth(req, context)
    },
    onResponse: check('assign-staff', [200, 404]),
  },

  // 27. Unassign staff
  {
    method: 'DELETE', path: '/admin/treks/0/staff',
    setupRequest(req, context) {
      req.path = `/admin/treks/${context.newTrekId || context.existingTrekId || 1}/staff`
      return withAuth(req, context)
    },
    onResponse: check('unassign-staff', [200, 404]),
  },

  // 28. Cancel a booking (if one exists)
  {
    method: 'POST', path: '/admin/bookings/0/cancel',
    setupRequest(req, context) {
      req.path = `/admin/bookings/${context.existingBookingId || 1}/cancel`
      return withAuth(json(req, {}), context)
    },
    onResponse: check('cancel-booking', [200, 400, 404, 409]),
  },

  // ── cleanup ───────────────────────────────────────────────────────────────

  // 29. Delete bench trek
  {
    method: 'DELETE', path: '/admin/treks/0',
    setupRequest(req, context) {
      req.path = `/admin/treks/${context.newTrekId || 1}`
      return withAuth(req, context)
    },
    onResponse: check('delete-trek', [200, 404]),
  },

  // 30. Delete bench staff
  {
    method: 'DELETE', path: '/admin/delete-staff/0',
    setupRequest(req, context) {
      req.path = `/admin/delete-staff/${context.newStaffId || 1}`
      return withAuth(req, context)
    },
    onResponse: check('delete-staff', [200, 404]),
  },

  // 31. Delete bench user
  {
    method: 'DELETE', path: '/admin/delete-user/0',
    setupRequest(req, context) {
      req.path = `/admin/delete-user/${context.newUserId || 1}`
      return withAuth(req, context)
    },
    onResponse: check('delete-user', [200, 404]),
  },

  // 32. Logout
  {
    method: 'POST', path: '/api/logout',
    setupRequest(req, context) { return withAuth(json(req, {}), context) },
    onResponse: check('logout', 200),
  },
]

// ── run ───────────────────────────────────────────────────────────────────────

console.log(`Admin bench: ${url.origin}  connections=${CONNECTIONS}  requests/flow=${requests.length}`)
console.log('Flow: login -> dashboard -> CRUD users/staff/treks -> assign/approve -> cleanup -> logout\n')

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
    console.log(`  ${fails > 0 ? 'FAIL' : 'pass'} ${name.padEnd(24)} calls=${count} fails=${fails}`)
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
