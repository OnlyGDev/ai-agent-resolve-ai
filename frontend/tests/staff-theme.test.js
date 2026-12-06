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
