import assert from 'node:assert/strict'
import test from 'node:test'
import { wantsTicketReview } from '../src/ticketIntent.js'

test('an explicit ticket request opens review without requiring an AI offer', () => {
  assert.equal(wantsTicketReview('Yes, create a ticket on this.', false), true)
  assert.equal(wantsTicketReview('Open a support ticket please', false), true)
})

test('short affirmatives open review only after an offer, never after a fix', () => {
  assert.equal(wantsTicketReview('Yes, please!', true), true)
  assert.equal(wantsTicketReview('Yes, please!', false), false)
  assert.equal(wantsTicketReview('Yes, that fixed it.', true), false)
  assert.equal(wantsTicketReview('No, do not create a ticket.', true), false)
})
