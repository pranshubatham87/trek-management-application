'use strict'

/**
 * READ LOAD TEST
 * Hammers every read (GET) endpoint with high concurrency for a sustained
 * duration. Pre-logs in all seed users BEFORE autocannon starts so the
 * login rate-limit never fires during the actual load run.
 *
 * Usage:
 *   node scripts/load-read.js
 *   BENCH_URL=http://localhost:8080 BENCH_CONNECTIONS=5000 BENCH_DURATION=60 node scripts/load-read.js
 *
 * What it tests:
 *   - nginx connection queue under load
 *   - gunicorn worker saturation
 *   - PostgreSQL read path (ORM, connection pool)
 *   - Redis cache hit / miss ratio
 *   - Response correctness under concurrent reads (no 5xx)
 */

const http  = require('node:http')
const https = require('node:https')
const autocannon = require('autocannon')

const BASE_URL   = process.env.BENCH_URL       || 'http://localhost:8080'
const CONNECTIONS = Number(process.env.BENCH_CONNECTIONS || 2000)
const DURATION    = Number(process.env.BENCH_DURATION    || 60)
const url = new URL(BASE_URL)

// ── seed credentials ──────────────────────────────────────────────────────────

const TREKKERS = Array.from({ length: 5 }, (_, i) => ({
  email:    `seed_trekker_${String(i + 1).padStart(3, '0')}@example.test`,
  password: `Trekker@2026-${String(i + 1).padStart(3, '0')}!`,
}))

const ADMIN = { email: 'admin@example.test', password: 'Admin@2026!' }

// ── http helpers ──────────────────────────────────────────────────────────────

function httpPost(path, body) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify(body)
    const lib = url.protocol === 'https:' ? https : http
    const req = lib.request({
      hostname: url.hostname,
      port:     url.port || (url.protocol === 'https:' ? 443 : 80),
      path,
      method: 'POST',
      headers: { 'content-type': 'application/json', 'content-length': Buffer.byteLength(payload) },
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

// ── pre-auth: login everyone BEFORE autocannon starts ────────────────────────

async function preAuth(users) {
  const pool = []
  for (const u of users) {
    try {
      const { status, cookies } = await httpPost('/api/login', { email: u.email, password: u.password })
      if (status === 200 && cookies.access_token) {
        pool.push({ cookie: cookieHeader(cookies), email: u.email })
        process.stdout.write(`  pre-auth  OK   ${u.email}\n`)
      } else {
        process.stdout.write(`  pre-auth  SKIP ${u.email} (status ${status})\n`)
      }
    } catch (e) {
      process.stdout.write(`  pre-auth  ERR  ${u.email}: ${e.message}\n`)
    }
  }
  return pool
}

// ── main ──────────────────────────────────────────────────────────────────────

;(async () => {
  console.log('READ LOAD TEST')
  console.log(`  target      : ${url.origin}`)
  console.log(`  connections : ${CONNECTIONS}`)
  console.log(`  duration    : ${DURATION}s`)
  console.log()
  console.log('Pre-authenticating users …')

  const pool = await preAuth([...TREKKERS, ADMIN])
  if (pool.length === 0) { console.error('No users authenticated — aborting.'); process.exitCode = 1; return }
  console.log(`  ${pool.length} session(s) ready\n`)

  // rotate cookie pool across connections
  let idx = 0
  const nextCookie = () => pool[idx++ % pool.length].cookie

  // Endpoints that are safe to hammer repeatedly (all GETs, no state mutation)
  const READ_PATHS = [
    '/user/treks',
    '/user/treks?page=1&per_page=10',
    '/user/bookings',
    '/user/dashboard',
    '/health/live',
    '/admin/dashboard',
    '/admin/users?page=1&per_page=10',
    '/admin/treks?page=1&per_page=10',
  ]
  let pathIdx = 0

  const statuses = {}
  let totalReqs = 0, errors5xx = 0

  const instance = autocannon({
    url: url.origin,
    connections: CONNECTIONS,
    duration: DURATION,
    pipelining: 1,
    timeout: 10,
    requests: READ_PATHS.map(path => ({
      method: 'GET',
      path,
      setupRequest(req, context) {
        if (!context._cookie) context._cookie = nextCookie()
        req.headers = { ...req.headers, cookie: context._cookie }
        return req
      },
      onResponse(status, _body, _context) {
        statuses[status] = (statuses[status] || 0) + 1
        totalReqs++
        if (status >= 500) errors5xx++
      },
    })),
    setupClient(client) {
      client.on('connError', () => {})
    },
  }, (err, result) => {
    if (err) { console.error('autocannon error:', err.message); process.exitCode = 1; return }

    console.log('\n── READ LOAD RESULTS ──────────────────────────────────────────')
    console.log(`  Duration       : ${result.duration}s`)
    console.log(`  Connections    : ${result.connections}`)
    console.log(`  Requests total : ${result.requests.total}`)
    console.log(`  Throughput     : ${result.requests.average.toFixed(1)} req/s`)
    console.log(`  Latency avg    : ${result.latency.average}ms`)
    console.log(`  Latency p50    : ${result.latency.p50}ms`)
    console.log(`  Latency p95    : ${result.latency.p95}ms`)
    console.log(`  Latency p99    : ${result.latency.p99}ms`)
    console.log(`  Latency max    : ${result.latency.max}ms`)
    console.log(`  Status counts  : ${JSON.stringify(statuses)}`)
    console.log(`  5xx errors     : ${errors5xx}`)
    console.log('───────────────────────────────────────────────────────────────')

    if (errors5xx > 0) {
      console.error(`\nFAIL — ${errors5xx} server errors detected under read load`)
      process.exitCode = 1
    } else {
      console.log('\nPASS — zero server errors under read load')
    }
  })

  autocannon.track(instance, { renderProgressBar: true })
})()
