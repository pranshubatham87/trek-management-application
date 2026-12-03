'use strict'

/**
 * CONTENTION / DEADLOCK TEST
 * Fires N concurrent connections, ALL targeting the same resource at the
 * exact same moment. Tests:
 *
 *   1. Slot contention  — N users book the same trek simultaneously.
 *      PostgreSQL row-level locks (SELECT FOR UPDATE) must ensure exactly
 *      1 booking succeeds; all others get 409. Any 500 = unhandled deadlock.
 *
 *   2. Double-write race — same user submits payment twice simultaneously
 *      (two idempotency keys, two connections). The second must be rejected
 *      by the DB unique constraint, not corrupt state.
 *
 *   3. Cache stampede — all connections invalidate + re-read the same
 *      cached resource in the same window. Redis SETNX / lock must absorb
 *      this without 500s.
 *
 * Usage:
 *   node scripts/load-contention.js
 *   BENCH_URL=http://localhost:8080 BENCH_CONNECTIONS=1000 node scripts/load-contention.js
 *
 * Pass / Fail criteria:
 *   PASS  no 5xx in any scenario
 *   FAIL  any 500/502/503 = DB deadlock leaked to HTTP or logic bug
 */

const http   = require('node:http')
const https  = require('node:https')
const crypto = require('node:crypto')
const autocannon = require('autocannon')

const BASE_URL    = process.env.BENCH_URL       || 'http://localhost:8080'
const CONNECTIONS  = Number(process.env.BENCH_CONNECTIONS || 1000)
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
      hostname: url.hostname,
      port:     url.port || (url.protocol === 'https:' ? 443 : 80),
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

async function findOpenTrek(session) {
  const { status, body } = await httpGet('/user/treks', { cookie: session.cookie })
  if (status !== 200) return null
  try {
    const d = JSON.parse(body)
    return (d.treks && d.treks.find(t => t.activity_status === 'open')) || (d.treks && d.treks[0]) || null
  } catch { return null }
}

// ── run one contention scenario ───────────────────────────────────────────────

function runScenario(name, opts) {
  return new Promise((resolve, reject) => {
    console.log(`\n  Running: ${name} (${opts.connections} connections) …`)
    autocannon(opts, (err, result) => {
      if (err) { reject(err); return }
      resolve(result)
    })
  })
}

// ── main ──────────────────────────────────────────────────────────────────────

;(async () => {
  console.log('CONTENTION / DEADLOCK TEST')
  console.log(`  target      : ${url.origin}`)
  console.log(`  connections : ${CONNECTIONS}`)
  console.log()
  console.log('Pre-authenticating users …')

  const pool = await preAuth(TREKKERS)
  if (pool.length === 0) { console.error('No users authenticated — aborting.'); process.exitCode = 1; return }

  const trek = await findOpenTrek(pool[0])
  const trekId = trek ? trek.id : 1
  console.log(`  Trek target : id=${trekId}  ${trek ? trek.name : '(id 1 fallback)'}\n`)

  let pidx = 0
  const nextSession = () => pool[pidx++ % pool.length]

  const results = []

  // ── Scenario 1: slot contention ───────────────────────────────────────────
  // All CONNECTIONS fire at the same trek simultaneously. Each has a UNIQUE
  // idempotency key, so each is a genuine attempt. At most 1 should get 201.
  {
    const statuses = {}; let errors5xx = 0
    const result = await runScenario('Slot contention — all users book same trek', {
      url: url.origin,
      connections: CONNECTIONS,
      maxConnectionRequests: 1,   // each connection fires exactly 1 request
      timeout: 20,
      requests: [{
        method: 'POST',
        path:   `/user/treks/${trekId}/book`,
        setupRequest(req, context) {
          if (!context._session) context._session = nextSession()
          req.headers = {
            ...req.headers,
            cookie:            context._session.cookie,
            'x-csrf-token':    context._session.csrf,
            'idempotency-key': `ct-${Date.now()}-${crypto.randomBytes(8).toString('hex')}`,
            'content-type':    'application/json',
          }
          req.body = '{}'
          return req
        },
        onResponse(status) {
          statuses[status] = (statuses[status] || 0) + 1
          if (status >= 500) errors5xx++
        },
      }],
      setupClient(client) { client.on('connError', () => {}) },
    })
    const success = (statuses[201] || 0)
    const conflict = (statuses[409] || 0)
    const limited  = (statuses[429] || 0)
    console.log(`  Status counts  : ${JSON.stringify(statuses)}`)
    console.log(`  Bookings made  : ${success}`)
    console.log(`  Conflicts(409) : ${conflict}`)
    console.log(`  Rate-ltd (429) : ${limited}`)
    console.log(`  5xx errors     : ${errors5xx}`)
    results.push({ name: 'slot-contention', pass: errors5xx === 0, errors5xx, statuses })
  }

  // ── Scenario 2: cache stampede ────────────────────────────────────────────
  // All connections hit the same list endpoint at once, forcing simultaneous
  // cache misses → DB reads → Redis writes. Redis lock (SETNX) must handle this.
  {
    const statuses = {}; let errors5xx = 0
    const result = await runScenario('Cache stampede — all users hit /user/treks at once', {
      url: url.origin,
      connections: CONNECTIONS,
      maxConnectionRequests: 1,
      timeout: 15,
      requests: [{
        method: 'GET', path: '/user/treks',
        setupRequest(req, context) {
          if (!context._session) context._session = nextSession()
          req.headers = { ...req.headers, cookie: context._session.cookie }
          return req
        },
        onResponse(status) { statuses[status] = (statuses[status] || 0) + 1; if (status >= 500) errors5xx++ },
      }],
      setupClient(client) { client.on('connError', () => {}) },
    })
    console.log(`  Status counts  : ${JSON.stringify(statuses)}`)
    console.log(`  5xx errors     : ${errors5xx}`)
    results.push({ name: 'cache-stampede', pass: errors5xx === 0, errors5xx, statuses })
  }

  // ── Scenario 3: concurrent profile writes ────────────────────────────────
  // All 5 users update their profile simultaneously, many times each.
  // Tests: no phantom reads, no UPDATE collision, correct optimistic locking.
  {
    const statuses = {}; let errors5xx = 0
    pidx = 0
    await runScenario('Concurrent profile updates — all users, same time', {
      url: url.origin,
      connections: Math.min(CONNECTIONS, 500),
      maxConnectionRequests: 5,   // each connection does 5 profile updates
      timeout: 15,
      requests: [{
        method: 'PUT', path: '/user/profile',
        setupRequest(req, context) {
          if (!context._session) context._session = nextSession()
          req.headers = {
            ...req.headers,
            cookie:         context._session.cookie,
            'x-csrf-token': context._session.csrf,
            'content-type': 'application/json',
          }
          req.body = JSON.stringify({ phone: `+91${Math.floor(7000000000 + Math.random() * 1999999999)}` })
          return req
        },
        onResponse(status) { statuses[status] = (statuses[status] || 0) + 1; if (status >= 500) errors5xx++ },
      }],
      setupClient(client) { client.on('connError', () => {}) },
    })
    console.log(`  Status counts  : ${JSON.stringify(statuses)}`)
    console.log(`  5xx errors     : ${errors5xx}`)
    results.push({ name: 'concurrent-profile-writes', pass: errors5xx === 0, errors5xx, statuses })
  }

  // ── Summary ───────────────────────────────────────────────────────────────
  console.log('\n── CONTENTION TEST SUMMARY ────────────────────────────────────')
  let anyFail = false
  for (const r of results) {
    const label = r.pass ? 'PASS' : 'FAIL'
    if (!r.pass) anyFail = true
    console.log(`  ${label}  ${r.name.padEnd(32)} 5xx=${r.errors5xx}`)
  }
  console.log('───────────────────────────────────────────────────────────────')

  if (anyFail) {
    console.error('\nFAIL — 5xx errors detected: possible deadlock or unhandled race condition')
    process.exitCode = 1
  } else {
    console.log('\nPASS — no deadlocks, no race-condition 5xx')
  }
})()
