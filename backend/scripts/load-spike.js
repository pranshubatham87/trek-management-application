'use strict'

/**
 * SPIKE / RAMP-UP LOAD TEST
 * Ramps concurrent connections from low to very high in steps, measuring
 * throughput and latency at each level. Finds where the application starts
 * to degrade (latency spikes, throughput drops, 5xx appears).
 *
 * Usage:
 *   node scripts/load-spike.js
 *   BENCH_URL=http://localhost:8080 BENCH_STEP_DURATION=10 node scripts/load-spike.js
 *
 * What it tests:
 *   - Throughput ceiling: req/s when fully saturated
 *   - Latency at each concurrency level
 *   - Breaking point: when 5xx first appears
 *   - Recovery: does latency return after the spike drops?
 *
 * Ramp levels (connections):
 *   10 → 50 → 100 → 250 → 500 → 1000 → 2000 → 5000 → 10000
 *   Each step runs BENCH_STEP_DURATION seconds (default 10s).
 *   After the spike, one cooldown step at 50 connections tests recovery.
 */

const http   = require('node:http')
const https  = require('node:https')
const autocannon = require('autocannon')

const BASE_URL       = process.env.BENCH_URL           || 'http://localhost:8080'
const STEP_DURATION  = Number(process.env.BENCH_STEP_DURATION || 10)
const MAX_CONN       = Number(process.env.BENCH_MAX_CONN      || 10000)
const url = new URL(BASE_URL)

const TREKKERS = Array.from({ length: 5 }, (_, i) => ({
  email:    `seed_trekker_${String(i + 1).padStart(3, '0')}@example.test`,
  password: `Trekker@2026-${String(i + 1).padStart(3, '0')}!`,
}))

// Ramp levels — each is a {connections, label} step
const RAMP = [10, 50, 100, 250, 500, 1000, 2000, 5000, 10000, 20000]
  .filter(c => c <= MAX_CONN)
  .map(c => ({ connections: c, label: c < 1000 ? `${c}` : `${c / 1000}k` }))

// Add a recovery step at the end (same as step 2)
RAMP.push({ connections: 50, label: '50 (recovery)' })

// ── http helpers ──────────────────────────────────────────────────────────────

function httpPost(path, body) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify(body)
    const lib = url.protocol === 'https:' ? https : http
    const req = lib.request({
      hostname: url.hostname, port: url.port || (url.protocol === 'https:' ? 443 : 80),
      path, method: 'POST',
      headers: { 'content-type': 'application/json', 'content-length': Buffer.byteLength(payload) },
    }, res => {
      const cookies = {}
      for (const h of [].concat(res.headers['set-cookie'] || [])) {
        const pair = String(h).split(';')[0]; const sep = pair.indexOf('=')
        if (sep > 0) cookies[pair.slice(0, sep)] = pair.slice(sep + 1)
      }
      res.resume(); res.on('end', () => resolve({ status: res.statusCode, cookies }))
    })
    req.on('error', reject); req.end(payload)
  })
}

function cookieHeader(cookies) { return Object.entries(cookies).map(([k, v]) => `${k}=${v}`).join('; ') }

async function preAuth(users) {
  const pool = []
  for (const u of users) {
    try {
      const { status, cookies } = await httpPost('/api/login', { email: u.email, password: u.password })
      if (status === 200 && cookies.access_token) {
        pool.push(cookieHeader(cookies))
        process.stdout.write(`  pre-auth OK   ${u.email}\n`)
      }
    } catch (e) {
      process.stdout.write(`  pre-auth ERR  ${u.email}: ${e.message}\n`)
    }
  }
  return pool
}

function sleepMs(ms) {
  return new Promise(r => setTimeout(r, ms))
}

function runStep(connections, cookiePool) {
  return new Promise((resolve, reject) => {
    let idx = 0
    const statuses = {}
    autocannon({
      url: url.origin,
      connections,
      duration: STEP_DURATION,
      pipelining: 1,
      timeout: 10,
      requests: [{
        method: 'GET', path: '/user/treks',
        setupRequest(req, context) {
          if (!context._cookie) context._cookie = cookiePool[idx++ % cookiePool.length]
          req.headers = { ...req.headers, cookie: context._cookie }
          return req
        },
        onResponse(status) { statuses[status] = (statuses[status] || 0) + 1 },
      }],
      setupClient(c) { c.on('connError', () => {}) },
    }, (err, result) => {
      if (err) { reject(err); return }
      resolve({ result, statuses })
    })
  })
}

// ── main ──────────────────────────────────────────────────────────────────────

;(async () => {
  console.log('SPIKE / RAMP LOAD TEST')
  console.log(`  target         : ${url.origin}`)
  console.log(`  step duration  : ${STEP_DURATION}s`)
  console.log(`  ramp steps     : ${RAMP.map(s => s.label).join(' → ')}`)
  console.log()
  console.log('Pre-authenticating users …')

  const cookiePool = await preAuth(TREKKERS)
  if (cookiePool.length === 0) { console.error('No users authenticated — aborting.'); process.exitCode = 1; return }
  console.log(`  ${cookiePool.length} session(s) ready\n`)

  const rows = []

  for (const step of RAMP) {
    process.stdout.write(`  → ${String(step.label).padStart(14)} connections … `)
    try {
      const { result, statuses } = await runStep(step.connections, cookiePool)
      const errors5xx = Object.entries(statuses).filter(([s]) => Number(s) >= 500).reduce((a, [, v]) => a + v, 0)
      const reqPerSec = result.requests.average.toFixed(0)
      const p50  = result.latency.p50
      const p95  = result.latency.p95
      const p99  = result.latency.p99
      const flag = errors5xx > 0 ? ' ← 5xx ALERT' : ''
      console.log(`req/s=${String(reqPerSec).padStart(6)}  p50=${String(p50).padStart(6)}ms  p95=${String(p95).padStart(6)}ms  p99=${String(p99).padStart(6)}ms  5xx=${errors5xx}${flag}`)
      rows.push({ label: step.label, connections: step.connections, reqPerSec: Number(reqPerSec), p50, p95, p99, errors5xx })
    } catch (e) {
      console.log(`ERROR: ${e.message}`)
      rows.push({ label: step.label, connections: step.connections, reqPerSec: 0, p50: 0, p95: 0, p99: 0, errors5xx: -1, error: e.message })
    }
    // Brief pause between steps to let gunicorn queues drain
    await sleepMs(2000)
  }

  // ── summary table ─────────────────────────────────────────────────────────
  console.log('\n── SPIKE TEST SUMMARY ─────────────────────────────────────────')
  console.log('  Connections     req/s      p50      p95      p99   5xx')
  console.log('  ' + '─'.repeat(60))
  for (const r of rows) {
    const flag = r.errors5xx > 0 ? ' ← DEGRADED' : (r.errors5xx === -1 ? ' ← ERROR' : '')
    console.log(
      `  ${String(r.label).padStart(12)}` +
      `  ${String(r.reqPerSec).padStart(7)}` +
      `  ${String(r.p50).padStart(7)}ms` +
      `  ${String(r.p95).padStart(7)}ms` +
      `  ${String(r.p99).padStart(7)}ms` +
      `  ${String(r.errors5xx).padStart(5)}${flag}`
    )
  }
  console.log('  ' + '─'.repeat(60))

  // Find breaking point (first step with 5xx or latency p99 > 10s)
  const breaking = rows.find(r => r.errors5xx > 0 || r.p99 > 10000)
  if (breaking) {
    console.log(`\n  Breaking point: ~${breaking.connections} concurrent connections`)
    console.log(`    p99 latency  : ${breaking.p99}ms`)
    console.log(`    5xx errors   : ${breaking.errors5xx}`)
  } else {
    console.log('\n  No breaking point found in this range — system held.')
  }

  // Recovery check
  const recoveryStep = rows[rows.length - 1]
  const baselineStep = rows.find(r => r.connections === 50 && r !== recoveryStep)
  if (baselineStep && recoveryStep) {
    const recovered = recoveryStep.p95 <= baselineStep.p95 * 2
    console.log(`\n  Recovery check (50 conn after spike):`)
    console.log(`    baseline p95 : ${baselineStep.p95}ms`)
    console.log(`    post-spike p95: ${recoveryStep.p95}ms`)
    console.log(`    Result: ${recovered ? 'RECOVERED ✓' : 'STILL DEGRADED — may need restart'}`)
  }
})()
