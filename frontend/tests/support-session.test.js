import assert from 'node:assert/strict'
import test from 'node:test'
import { createSupportSession } from '../src/supportSession.js'

test('opening chat prefetches one token and subsequent messages go straight to POST', async () => {
  const calls = []
  let release
  const panel = createSupportSession(() => new Promise((resolve) => { release = resolve; calls.push('csrf') }),
    async (_path, options) => { calls.push(options.method); assert.equal(options.csrfToken, 'valid') })
  const warming = panel.warm()
  const first = panel.post('/send', { data: { message: 'order ref' } })
  await Promise.resolve()
  assert.deepEqual(calls, ['csrf'])
  release('valid')
  await Promise.all([warming, first])
  await panel.post('/send')
  assert.deepEqual(calls, ['csrf', 'POST', 'POST'])
})

test('a rejected POST is never silently replayed and the next send gets a fresh token', async () => {
  let fetched = 0
  let posted = 0
  const panel = createSupportSession(async () => `token-${++fetched}`, async (_path, options) => {
    posted += 1
    if (posted === 1) throw Object.assign(new Error('Expired token'), { status: 403 })
    return options.csrfToken
  })
  await assert.rejects(panel.post('/send'), /Expired token/)
  assert.equal(posted, 1)
  assert.equal(await panel.post('/send'), 'token-2')
})

test('expiry and closing the panel discard the token', async () => {
  let count = 0
  let now = 0
  const panel = createSupportSession(async () => `token-${++count}`, async () => {}, () => now)
  assert.equal(await panel.warm(), 'token-1')
  now += 301000
  assert.equal(await panel.warm(), 'token-2')
  panel.reset()
  assert.equal(await panel.warm(), 'token-3')
})
