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
