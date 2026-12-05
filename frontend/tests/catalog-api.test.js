import assert from 'node:assert/strict'
import test from 'node:test'
import { fetchCatalogList } from '../src/catalogApi.js'

test('loads both pages of the 50-product catalog without losing filters', async () => {
  const controller = new AbortController()
  const requests = []
  const rows = await fetchCatalogList('/api/products/?featured=true', controller.signal, async (target, options) => {
    const url = new URL(target)
    requests.push(url)
    assert.equal(options.signal, controller.signal)
    const page = Number(url.searchParams.get('page'))
    return {
      ok: true,
      json: async () => ({
        results: Array.from({ length: 25 }, (_, index) => (page - 1) * 25 + index + 1),
        next: page === 1 ? 'http://internal.invalid/api/products/?page=2' : null,
      }),
    }
  })
  assert.deepEqual(rows, Array.from({ length: 50 }, (_, index) => index + 1))
  assert.deepEqual(requests.map(url => url.search), ['?featured=true&page=1', '?featured=true&page=2'])
  assert.equal(requests[1].origin, requests[0].origin)
})

test('does not silently show an incomplete catalog when page two fails', async () => {
  let requests = 0
  const fetcher = async () => ++requests === 1
    ? { ok: true, json: async () => ({ results: ['first item'], next: '/api/products/?page=2' }) }
    : { ok: false }
  await assert.rejects(fetchCatalogList('/api/products/', undefined, fetcher), /Catalog unavailable/)
})
