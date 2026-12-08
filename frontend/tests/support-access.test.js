import assert from 'node:assert/strict'
import test from 'node:test'
import { supportAccess } from '../src/supportAccess.js'

test('browse-only Firebase hosts send guests to the real storefront login', () => {
  for (const origin of ['https://resolveai-4cb8b.web.app', 'https://resolveai-4cb8b.firebaseapp.com']) {
    assert.deepEqual(supportAccess(origin), {
      browseOnly: true,
      signInHref: 'https://resolveai.onlyg.dev/login',
    })
  }
})

test('custom storefront and local development keep their own login route', () => {
  for (const origin of ['https://resolveai.onlyg.dev', 'http://localhost:5173']) {
    assert.deepEqual(supportAccess(origin), { browseOnly: false, signInHref: '/login' })
  }
})

test('guest conversations and ticket reviews use separate support routes', async () => {
  const { supportConversationPath, supportTicketReviewPath } = await import('../src/supportAccess.js')
  assert.equal(supportConversationPath(null, true), '/api/support/guest/conversations/')
  assert.equal(supportConversationPath('chat-123', true), '/api/support/guest/conversations/chat-123/')
  assert.equal(supportTicketReviewPath('chat-123', true), '/api/support/guest/conversations/chat-123/ticket/')
  assert.equal(supportConversationPath('chat-123'), '/api/support/conversations/chat-123/')
  assert.equal(supportTicketReviewPath('chat-123'), '/api/support/tickets/from-chat/chat-123/')
})
