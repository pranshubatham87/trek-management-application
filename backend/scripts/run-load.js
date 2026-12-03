'use strict'

/**
 * FULL LOAD TEST SUITE — orchestrator
 *
 * Runs all load test scenarios in sequence and prints a final pass/fail table.
 *
 * Usage:
 *   node scripts/run-load.js
 *   BENCH_URL=http://localhost:8080 node scripts/run-load.js
 *
 *   # Customise per-test concurrency and duration:
 *   READ_CONNECTIONS=5000  READ_DURATION=60
 *   WRITE_CONNECTIONS=500  WRITE_DURATION=30
 *   CONTENTION_CONNECTIONS=1000
 *   SPIKE_MAX_CONN=10000   SPIKE_STEP=10
 *   BG_CONNECTIONS=200     BG_DURATION=45
 *
 * Before running:
 *   1. Expand Windows ephemeral ports (Admin PowerShell, once):
 *        netsh int ipv4 set dynamicport tcp start=1025 num=64510
 *   2. Stack must be up:
 *        podman start $(podman ps -aq)
 *        podman exec <nginx> nginx -s reload
 *
 * Tests:
 *   read        — GET endpoints, high concurrency, verifies zero 5xx
 *   write       — POST booking/update concurrently, verifies zero 5xx
 *   contention  — slot race, cache stampede, concurrent writes
 *   spike       — ramp 10 → 20k, finds breaking point, checks recovery
 *   background  — Celery task queue under booking flood
 */

const { execFileSync } = require('node:child_process')
const path = require('node:path')

const scriptsDir = __dirname
const BASE_URL   = process.env.BENCH_URL || 'http://localhost:8080'

const tests = [
  {
    name:   'read',
    file:   'load-read.js',
    env: {
      BENCH_CONNECTIONS: process.env.READ_CONNECTIONS  || '2000',
      BENCH_DURATION:    process.env.READ_DURATION     || '60',
    },
    description: 'GET flood — cache & DB read path',
  },
  {
    name:   'write',
    file:   'load-write.js',
    env: {
      BENCH_CONNECTIONS: process.env.WRITE_CONNECTIONS || '500',
      BENCH_DURATION:    process.env.WRITE_DURATION    || '30',
    },
    description: 'POST flood — booking & profile writes',
  },
  {
    name:   'contention',
    file:   'load-contention.js',
    env: {
      BENCH_CONNECTIONS: process.env.CONTENTION_CONNECTIONS || '1000',
    },
    description: 'Race conditions — slot lock, cache stampede, concurrent updates',
  },
  {
    name:   'background',
    file:   'load-background.js',
    env: {
      BENCH_CONNECTIONS: process.env.BG_CONNECTIONS || '200',
      BENCH_DURATION:    process.env.BG_DURATION    || '45',
    },
    description: 'Celery task queue — booking email flood',
  },
  {
    name:   'spike',
    file:   'load-spike.js',
    env: {
      BENCH_MAX_CONN:      process.env.SPIKE_MAX_CONN || '10000',
      BENCH_STEP_DURATION: process.env.SPIKE_STEP     || '10',
    },
    description: 'Ramp 10 → N concurrent — find breaking point',
  },
]

function hr(char = '═', width = 64) { return char.repeat(width) }

function sleepSync(ms) {
  if (ms <= 0) return
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
}

const results = []
const totalStart = Date.now()

console.log(hr())
console.log('  LOAD TEST SUITE')
console.log(`  Target : ${BASE_URL}`)
console.log(`  Tests  : ${tests.map(t => t.name).join(' → ')}`)
console.log(hr())

for (const t of tests) {
  console.log()
  console.log(hr('─'))
  console.log(`  ${t.name.toUpperCase().padEnd(16)} ${t.description}`)
  console.log(hr('─'))

  const env = {
    ...process.env,
    BENCH_URL: BASE_URL,
    ...t.env,
  }

  const start = Date.now()
  let exitCode = 0
  try {
    execFileSync(process.execPath, [path.join(scriptsDir, t.file)], {
      env,
      stdio: 'inherit',
    })
  } catch (err) {
    exitCode = err.status || 1
  }
  const elapsed = ((Date.now() - start) / 1000).toFixed(1)
  results.push({ name: t.name, description: t.description, exitCode, elapsed })

  // 5s cooldown between tests so the application can drain queues
  if (t !== tests[tests.length - 1]) {
    process.stdout.write('\n  Cooldown 5s …')
    sleepSync(5000)
    process.stdout.write(' done\n')
  }
}

const totalElapsed = ((Date.now() - totalStart) / 1000).toFixed(0)

console.log()
console.log(hr())
console.log('  LOAD TEST FINAL SUMMARY')
console.log(hr())

let anyFailed = false
for (const r of results) {
  const ok = r.exitCode === 0
  if (!ok) anyFailed = true
  const label = ok ? 'PASS' : 'FAIL'
  console.log(`  ${label}  ${r.name.padEnd(14)} ${r.elapsed.padStart(6)}s   ${r.description}`)
}

console.log(hr())
console.log(`  Total time : ${totalElapsed}s`)

if (anyFailed) {
  console.error('\n  One or more load tests reported failures — see output above.')
  process.exitCode = 1
} else {
  console.log('\n  All load tests passed.')
}
