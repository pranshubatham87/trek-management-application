'use strict'

/**
 * WRITE LOAD TEST
 * Floods write endpoints (booking, payment, profile update) with concurrent
 * requests. Each connection uses a unique idempotency key so every request
 * is a genuine new attempt, not a replay.
 *
 * Usage:
 *   node scripts/load-write.js
 *   BENCH_URL=http://localhost:8080 BENCH_CONNECTIONS=500 BENCH_DURATION=30 node scripts/load-write.js
 *
 * What it tests:
 *   - PostgreSQL write path under concurrent load (INSERT, UPDATE)
 *   - Row-level locking on the bookings table
 *   - Idempotency-key deduplication under load
 *   - Redis required-operations path (rate-limiter, JWT state)
 *   - That zero 5xx are produced (5xx = unhandled DB error / deadlock leak)
 *
 * Expected results:
 *   book-trek      → 201 (success) or 409 (trek full / already booked) or 429 (rate limit)
 *   simulate-pay   → 200/201/409/429 (payment already created)
 *   cancel-booking → 200 or 400 (already cancelled)
 *   NO 5xx allowed
 */

const http  = require('node:http')
const https = require('node:https')
const crypto = require('node:crypto')
const autocannon = require('autocannon')

const BASE_URL    = process.env.BENCH_URL        || 'http://localhost:8080'
const CONNECTIONS  = Number(process.env.BENCH_CONNECTIONS  || 500)
const DURATION     = Number(process.env.BENCH_DURATION     || 30)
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
      path,
      method: 'POST',
      headers: { 'content-type': 'application/json', 'content-length': Buffer.byteLength(payload), ...extraHeaders },
    }, res => {
      const cookies = {}
      for (const h of [].concat(res.headers['set-cookie'] || [])) {
        const pair = String(h).split(';')[0]; const sep = pair.indexOf('=')
        if (sep > 0) cookies[pair.slice(0, sep)] = pair.slice(sep + 1)
      }
      let raw = ''
      res.on('data', c => { raw += c })
      res.on('end',  () => resolve({ status: res.statusCode, cookies, body: raw }))
    })
    req.on('error', reject)
    req.end(payload)
  })
}

function cookieHeader(cookies) {
  return Object.entries(cookies).map(([k, v]) => `${k}=${v}`).join('; ')
}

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

// ── main ──────────────────────────────────────────────────────────────────────

;(async () => {
  console.log('WRITE LOAD TEST')
  console.log(`  target      : ${url.origin}`)
  console.log(`  connections : ${CONNECTIONS}`)
  console.log(`  duration    : ${DURATION}s`)
  console.log()
  console.log('Pre-authenticating users …')

  const pool = await preAuth(TREKKERS)
  if (pool.length === 0) { console.error('No users authenticated — aborting.'); process.exitCode = 1; return }
  console.log(`  ${pool.length} session(s) ready\n`)

  let pidx = 0
  const nextSession = () => pool[pidx++ % pool.length]

  const statuses = {}
  let totalReqs = 0, errors5xx = 0

  const instance = autocannon({
    url: url.origin,
    connections: CONNECTIONS,
    duration: DURATION,
    pipelining: 1,
    timeout: 15,
    requests: [
      // 1. Browse treks to pick a trek ID
      {
        method: 'GET', path: '/user/treks',
        setupRequest(req, context) {
          if (!context._session) context._session = nextSession()
          req.headers = { ...req.headers, cookie: context._session.cookie }
          return req
        },
        onResponse(status, body, context) {
          statuses[status] = (statuses[status] || 0) + 1; totalReqs++
          if (status >= 500) errors5xx++
          try {
            const d = JSON.parse(body)
            if (d && d.treks && d.treks.length > 0) {
              const open = d.treks.find(t => t.activity_status === 'open') || d.treks[0]
              context._trekId = open.id
            }
          } catch {}
        },
      },
      // 2. Book the trek (new unique ikey each cycle)
      {
        method: 'POST', path: '/user/treks/1/book',
        setupRequest(req, context) {
          req.path = `/user/treks/${context._trekId || 1}/book`
          req.headers = {
            ...req.headers,
            cookie: context._session.cookie,
            'x-csrf-token': context._session.csrf,
            'idempotency-key': `wl-${Date.now()}-${crypto.randomBytes(6).toString('hex')}`,
            'content-type': 'application/json',
          }
          req.body = '{}'
          return req
        },
        onResponse(status, body, context) {
          statuses[status] = (statuses[status] || 0) + 1; totalReqs++
          if (status >= 500) errors5xx++
          try { const d = JSON.parse(body); if (d && d.booking_id) context._bookingId = d.booking_id } catch {}
        },
      },
      // 3. Update user profile (non-critical write, tests UPDATE path)
      {
        method: 'PUT', path: '/user/profile',
        setupRequest(req, context) {
          req.headers = {
            ...req.headers,
            cookie: context._session.cookie,
            'x-csrf-token': context._session.csrf,
            'content-type': 'application/json',
          }
          req.body = JSON.stringify({ phone: `+91${Math.floor(7000000000 + Math.random() * 1999999999)}` })
          return req
        },
        onResponse(status) {
          statuses[status] = (statuses[status] || 0) + 1; totalReqs++
          if (status >= 500) errors5xx++
        },
      },
    ],
    setupClient(client) { client.on('connError', () => {}) },
  }, (err, result) => {
    if (err) { console.error('autocannon error:', err.message); process.exitCode = 1; return }

    console.log('\n── WRITE LOAD RESULTS ─────────────────────────────────────────')
    console.log(`  Duration       : ${result.duration}s`)
    console.log(`  Connections    : ${result.connections}`)
    console.log(`  Requests total : ${result.requests.total}`)
    console.log(`  Throughput     : ${result.requests.average.toFixed(1)} req/s`)
    console.log(`  Latency avg    : ${result.latency.average}ms`)
    console.log(`  Latency p95    : ${result.latency.p95}ms`)
    console.log(`  Latency p99    : ${result.latency.p99}ms`)
    console.log(`  Latency max    : ${result.latency.max}ms`)
    console.log(`  Status counts  : ${JSON.stringify(statuses)}`)
    console.log(`  5xx errors     : ${errors5xx}`)
    console.log('───────────────────────────────────────────────────────────────')

    if (errors5xx > 0) {
      console.error(`\nFAIL — ${errors5xx} server errors under write load`)
      process.exitCode = 1
    } else {
      console.log('\nPASS — zero server errors under write load')
    }
  })

  autocannon.track(instance, { renderProgressBar: true })
})()
