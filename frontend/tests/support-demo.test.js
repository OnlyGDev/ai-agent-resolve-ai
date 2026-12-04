import assert from 'node:assert/strict'
import test from 'node:test'
import { activeSupportTickets, cleanSupportMessage, maxMessageLength, supportReply, supportTopics } from '../src/supportDemo.js'

test('starter topics have unique IDs and nonempty prompts', () => {
  assert.equal(new Set(supportTopics.map(({ id }) => id)).size, 4)
  assert.ok(supportTopics.every(({ question }) => question.trim().length > 0))
})

test('composer ignores whitespace and limits message length', () => {
  assert.equal(cleanSupportMessage('  \n '), '')
  assert.equal(cleanSupportMessage('  demo  '), 'demo')
  assert.equal(cleanSupportMessage('x'.repeat(800)).length, maxMessageLength)
})

test('generic tracking points to My orders without inventing a status', () => {
  assert.equal(supportReply('tracking').link.href, '/account/orders')
  assert.doesNotMatch(supportReply('tracking').text, /dispatched|delayed|delivered/i)
})

test('tracking only shows passed-in order context', () => {
  const order = { id: '00000000-0000-4000-8000-000000000001' }
  const delayed = supportReply('tracking', { ...order, tracking: { label: 'Dispatched', is_delayed: true } })
  assert.match(delayed.text, /Dispatched.*estimate has passed/)
  assert.equal(delayed.link.href, '/account/orders/' + order.id + '/tracking')
  assert.doesNotMatch(supportReply('tracking', order).text, /Dispatched/)
})

test('returns, human handoff and free text state the demo limits', () => {
  assert.match(supportReply('returns').text, /refunds are processed/)
  assert.match(supportReply('team').text, /no ticket or message was sent/)
  assert.match(supportReply().text, /doesn’t read or answer free-form messages/)
})

test('open ticket list excludes resolved, closed and unknown statuses', () => {
  const input = ['open', 'in_progress', 'resolved', 'closed', 'unexpected'].map((status) => ({ status }))
  assert.deepEqual(activeSupportTickets(input).map(({ status }) => status), ['open', 'in_progress'])
})
