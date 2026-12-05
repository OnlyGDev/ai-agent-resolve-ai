import test from 'node:test'
import assert from 'node:assert/strict'
import { isBackdropEvent } from '../src/dialogBackdrop.js'

test('assistant backdrop hit test excludes the panel and its children', () => {
  const dialog = {getBoundingClientRect: () => ({left: 400, right: 700, top: 50, bottom: 500})}
  const click = (clientX, clientY, target=dialog) => isBackdropEvent({clientX, clientY, target, currentTarget: dialog})
  assert.equal(click(100, 100), true)
  assert.equal(click(701, 100), true)
  assert.equal(click(450, 20), true)
  assert.equal(click(450, 501), true)
  assert.equal(click(400, 50), false)
  assert.equal(click(500, 100), false)
  assert.equal(click(100, 100, {}), false)
})
