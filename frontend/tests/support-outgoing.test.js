import assert from 'node:assert/strict'
import test from 'node:test'
import { visibleSupportMessages } from '../src/supportOutgoing.js'

const outgoing = { chatId: 'order-chat', key: 'client-uuid', text: 'D57BC21D' }
const history = [{ id: 'earlier', role: 'customer', text: outgoing.text, client_message_id: 'different-uuid' }]

test('shows the submitted message immediately, even if an earlier message had the same text', () => {
  const rows = visibleSupportMessages(history, outgoing.chatId, outgoing)
  assert.equal(rows.length, 2)
  assert.deepEqual(rows.at(-1), { id: 'outgoing-client-uuid', role: 'customer', text: 'D57BC21D' })
  assert.equal(history.length, 1)
})

test('never duplicates the echoed message when its authoritative snapshot arrives', () => {
  const confirmed = [...history, { id: 'saved', role: 'customer', client_message_id: outgoing.key }]
  assert.equal(visibleSupportMessages(confirmed, outgoing.chatId, outgoing), confirmed)
})

test('never echoes across chats, and drops the temporary bubble when sending ends', () => {
  assert.equal(visibleSupportMessages(history, 'different-chat', outgoing), history)
  assert.equal(visibleSupportMessages(history, outgoing.chatId, null), history)
})
