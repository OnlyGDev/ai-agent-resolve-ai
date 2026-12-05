import { apiCredentials, apiUrl } from './apiEndpoints.js'

export async function accountRequest(path, { method = 'GET', data, signal, extraHeaders, onResponse } = {}) {
  const headers = { Accept: 'application/json', ...extraHeaders }
  if (method !== 'GET') {
    const csrf = await fetch(apiUrl('/api/auth/csrf/'), { credentials: apiCredentials, cache: 'no-store', signal })
    const token = csrf.ok && (await csrf.json()).csrf_token
    if (!token) throw new Error('Could not start a secure session. Try again.')
    headers['X-CSRFToken'] = token
    headers['Content-Type'] = 'application/json'
  }
  const response = await fetch(apiUrl(path), {
    method, headers, signal, credentials: apiCredentials, cache: 'no-store',
    body: method === 'GET' ? undefined : JSON.stringify(data ?? {}),
  })
  const payload = await response.json().catch(() => null)
  if (!response.ok || !payload) {
    const error = new Error(payload?.error || 'Studio Shop couldn’t complete that request. Try again.')
    error.status = response.status
    throw error
  }
  onResponse?.(response)
  return payload
}

