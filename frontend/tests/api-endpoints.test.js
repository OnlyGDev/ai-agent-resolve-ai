import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createApiEndpoints } from '../src/apiEndpoints.js'

test('local development keeps paths and cookies on the Vite origin', () => {
  const api = createApiEndpoints('local')
  assert.equal(api.apiUrl('/api/health/'), '/api/health/')
  assert.equal(api.apiCredentials, 'same-origin')
  assert.equal(api.apiAssetUrl('/static/catalog/item.svg'), '/static/catalog/item.svg')
  assert.equal(api.supportSocketUrl('abc', 'http://localhost:5173'), 'ws://localhost:5173/ws/support/abc/')
})

test('missing or blank override targets Django on the live API hostname', () => {
  const api = createApiEndpoints()
  assert.equal(createApiEndpoints('').apiUrl('/api/health/'), 'https://api-resolveai.onlyg.dev/api/health/')
  assert.equal(api.apiUrl('/api/products/?featured=true'), 'https://api-resolveai.onlyg.dev/api/products/?featured=true')
  assert.equal(api.apiCredentials, 'include')
  assert.equal(api.apiAssetUrl('/static/catalog/item.svg'), 'https://api-resolveai.onlyg.dev/static/catalog/item.svg')
  assert.equal(api.apiAssetUrl('https://images.example.test/item.png'), 'https://images.example.test/item.png')
  assert.equal(api.apiAssetUrl('/studio-photos/lamp.jpg'), '/studio-photos/lamp.jpg')
  assert.equal(api.supportSocketUrl('abc/1', 'https://resolveai.onlyg.dev'), 'wss://api-resolveai.onlyg.dev/ws/support/abc%2F1/')
})

test('an explicit origin override can point development at another API', () => {
  const api = createApiEndpoints('http://127.0.0.1:8000/')
  assert.equal(api.apiUrl('/api/health/'), 'http://127.0.0.1:8000/api/health/')
  assert.equal(api.supportSocketUrl('abc', 'http://localhost:5173'), 'ws://127.0.0.1:8000/ws/support/abc/')
})

test('backend config rejects insecure remote origins, embedded secrets, and path prefixes', () => {
  for (const origin of ['http://api.example.test', 'https://user:secret@api.example.test', 'https://api.example.test/api/']) {
    assert.throws(() => createApiEndpoints(origin), /VITE_API_BASE_URL/)
  }
  assert.throws(() => createApiEndpoints().apiUrl('//other.example.test'), /API path/)
})
