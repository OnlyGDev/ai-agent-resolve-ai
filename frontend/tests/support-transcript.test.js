import assert from 'node:assert/strict'
import test from 'node:test'
import { setImmediate as flush, setTimeout as delay } from 'node:timers/promises'
import { createTranscriptLoader } from '../src/supportTranscript.js'

function harness(timeoutMs) {
  const requests = []
  const received = []
  let failures = 0
  const loader = createTranscriptLoader({
    request: (signal) => new Promise((resolve, reject) => requests.push({ resolve, reject, signal })),
    onPayload: (payload) => received.push(payload.conversation.updated_at),
    onFailure: () => { failures += 1 },
    timeoutMs,
  })
  const resolve = (index, revision) => requests[index].resolve({ conversation: { updated_at: revision } })
  return { ...loader, requests, received, resolve, failures: () => failures }
}

test('socket notices never cancel the opening HTTP read or cause redundant reads', async () => {
  const h = harness()
  try {
    h.refresh()
    h.refresh('2026-12-07T08:20:10Z')
    h.refresh('2026-12-07T08:20:11Z')
    await flush()
    assert.equal(h.requests.length, 1)
    assert.equal(h.requests[0].signal.aborted, false)
    h.resolve(0, '2026-12-07T08:20:11Z')
    await flush()
    assert.equal(h.requests.length, 1)
    assert.deepEqual(h.received, ['2026-12-07T08:20:11Z'])
  } finally {
    h.dispose()
  }
})

test('a genuinely newer revision refreshes only after the first transcript is shown', async () => {
  const h = harness()
  try {
    h.refresh()
    h.refresh('2026-12-07T08:20:12Z')
    await flush()
    h.resolve(0, '2026-12-07T08:20:10Z')
    await flush()
    assert.deepEqual(h.received, ['2026-12-07T08:20:10Z'])
    assert.equal(h.requests.length, 2)
  } finally {
    h.dispose()
  }
})

test('a stalled read times out and can be retried without reloading the page', async () => {
  const h = harness(15)
  try {
    h.refresh()
    await delay(25)
    assert.equal(h.requests[0].signal.aborted, true)
    assert.equal(h.failures(), 1)
    h.refresh()
    await flush()
    h.resolve(1, '2026-12-07T08:20:12Z')
    await flush()
    assert.deepEqual(h.received, ['2026-12-07T08:20:12Z'])
  } finally {
    h.dispose()
  }
})
