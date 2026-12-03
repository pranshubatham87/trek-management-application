'use strict'

/**
 * Run all bench scripts sequentially and print a final summary.
 *
 * Usage (from the backend/ directory):
 *   node scripts/run-all.js
 *   BENCH_URL=http://localhost:8080 BENCH_CONNECTIONS=5 node scripts/run-all.js
 *
 * The login endpoint is rate-limited to 10/minute. auth+admin together exhaust
 * that budget, so run-all waits BENCH_LOGIN_WAIT seconds (default 65) before
 * starting the user/staff/payment scripts. Set BENCH_LOGIN_WAIT=0 to skip.
 */

const { execFileSync } = require('node:child_process')
const path = require('node:path')

const scriptsDir = __dirname
const scripts = [
  { name: 'auth',    file: 'auth-bench.js' },
  { name: 'admin',   file: 'admin-bench.js' },
  // pause here — login rate-limit resets after 1 minute
  { name: 'user',    file: 'user-bench.js' },
  // staff bench uses 1 connection: staff endpoints are slow under concurrent load
  // and autocannon drops connections mid-flow at higher concurrency
  { name: 'staff',   file: 'staff-bench.js', connections: '1' },
  { name: 'payment', file: 'payment-bench.js' },
]

// Pause before these script indexes so the login rate-limit (10/min) resets.
// user(2): auth+admin exhaust the 10/min budget. payment(4): user+staff do the same.
const RATE_LIMIT_PAUSE_BEFORE = new Set([2, 4])
const LOGIN_WAIT_MS = Number(process.env.BENCH_LOGIN_WAIT ?? 65) * 1000

const BASE_URL = process.env.BENCH_URL || 'http://localhost'
const CONNECTIONS = process.env.BENCH_CONNECTIONS || '5'

function sleepSync(ms) {
  if (ms <= 0) return
  const end = Date.now() + ms
  let remaining = ms
  while (remaining > 0) {
    const tick = Math.min(remaining, 2000)
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, tick)
    remaining = end - Date.now()
    if (remaining > 1000) {
      process.stdout.write(`\r  Waiting for login rate-limit to reset … ${Math.ceil(remaining / 1000)}s left  `)
    }
  }
  process.stdout.write('\r' + ' '.repeat(60) + '\r')
}

const results = []
const totalStart = Date.now()

// Track when each rate-limit window started (the first login-consuming script in that window)
const windowStart = [Date.now(), null]  // window[0]=auth+admin window, window[1]=user+staff window

for (let i = 0; i < scripts.length; i++) {
  const s = scripts[i]

  if (RATE_LIMIT_PAUSE_BEFORE.has(i) && LOGIN_WAIT_MS > 0) {
    // window[0] started when the whole run started; window[1] starts when user bench starts
    const winIdx = i === 2 ? 0 : 1
    const winStart = winIdx === 0 ? totalStart : (windowStart[1] || totalStart)
    const elapsed = Date.now() - winStart
    const wait = Math.max(0, LOGIN_WAIT_MS - elapsed)
    const label = i === 2 ? 'user/staff/payment' : 'payment'
    if (wait > 500) {
      console.log(`\n  [rate-limit] Pausing ${Math.ceil(wait / 1000)}s before ${label} scripts …`)
      sleepSync(wait)
    }
    if (i === 2) windowStart[1] = Date.now()
  }
  if (i === 2) windowStart[1] = windowStart[1] || Date.now()

  console.log('\n' + '═'.repeat(60))
  console.log(`  Running: ${s.name}  (${s.file})`)
  console.log('═'.repeat(60))

  const env = {
    ...process.env,
    BENCH_URL: BASE_URL,
    BENCH_CONNECTIONS: s.connections || CONNECTIONS,
    AUTH_BENCH_URL: BASE_URL,
    AUTH_BENCH_CONNECTIONS: Math.min(Number(CONNECTIONS), 5).toString(),
  }

  const start = Date.now()
  let exitCode = 0
  try {
    execFileSync(process.execPath, [path.join(scriptsDir, s.file)], {
      env,
      stdio: 'inherit',
    })
  } catch (err) {
    exitCode = err.status || 1
  }
  const elapsed = ((Date.now() - start) / 1000).toFixed(1)
  results.push({ name: s.name, exitCode, elapsed })
}

const totalElapsed = ((Date.now() - totalStart) / 1000).toFixed(1)

console.log('\n' + '═'.repeat(60))
console.log('  FINAL SUMMARY')
console.log('═'.repeat(60))
let anyFailed = false
for (const r of results) {
  const ok = r.exitCode === 0
  if (!ok) anyFailed = true
  console.log(`  ${ok ? 'PASS' : 'FAIL'} ${r.name.padEnd(10)} (${r.elapsed}s)`)
}
console.log(`\nTotal time: ${totalElapsed}s`)
if (anyFailed) {
  console.error('\nOne or more scripts reported failures. See output above.')
  process.exitCode = 1
} else {
  console.log('\nAll scripts passed.')
}
