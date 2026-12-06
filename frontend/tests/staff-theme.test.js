import { canShowStaffWorkspace } from '../src/staff/staffNavigation.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import { readStaffTheme, saveStaffTheme } from '../src/staff/staffTheme.js'

test('staff theme defaults to OS and stores the explicit staff-only choice', () => {
  const data = new Map()
  const browser = { localStorage: { getItem: (key) => data.get(key), setItem: (key, value) => data.set(key, value) },
    matchMedia: () => ({ matches: true }) }
  assert.equal(readStaffTheme(browser), 'dark')
  saveStaffTheme(browser, 'light')
  assert.equal(readStaffTheme(browser), 'light')
  assert.deepEqual([...data], [['studio-shop.staff-theme', 'light']])
  saveStaffTheme(browser, 'invalid')
  assert.equal(readStaffTheme(browser), 'light')
})

test('restricted storage does not prevent admin sign-in or theme rendering', () => {
  const browser = { get localStorage() { throw new Error('blocked') }, matchMedia: () => ({ matches: false }) }
  assert.equal(readStaffTheme(browser), 'light')
  assert.doesNotThrow(() => saveStaffTheme(browser, 'dark'))
})

test('staff workspace runs on the custom domain and local dev, not public previews', () => {
  assert.equal(canShowStaffWorkspace(false, 'https://resolveai.onlyg.dev'), true)
  assert.equal(canShowStaffWorkspace(true, 'http://localhost:5173'), true)
  assert.equal(canShowStaffWorkspace(false, 'https://resolveai-4cb8b.web.app'), false)
  assert.equal(canShowStaffWorkspace(false, 'https://resolveai.onlyg.dev.example.test'), false)
})
