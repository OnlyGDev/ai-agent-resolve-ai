// This is public configuration, not a place for credentials.
export const LIVE_API_ORIGIN = 'https://api-resolveai.onlyg.dev'

export function createApiEndpoints(configuredOrigin) {
  const value = configuredOrigin?.trim() || LIVE_API_ORIGIN
  let origin = ''
  if (value !== 'local') {
    const url = new URL(value)
    const isLocal = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
    if ((url.protocol !== 'https:' && !(isLocal && url.protocol === 'http:')) ||
        url.username || url.password || url.pathname !== '/' || url.search || url.hash) {
      throw new Error('VITE_API_BASE_URL must be local or an HTTPS origin (HTTP only for loopback).')
    }
    origin = url.origin
  }

  return {
    apiUrl(path) {
      if (!path.startsWith('/api/')) throw new Error('Expected a Studio Shop API path.')
      return origin + path
    },
    apiCredentials: origin ? 'include' : 'same-origin',
    apiAssetUrl(path) {
      return path?.startsWith('/static/') || path?.startsWith('/media/') ? origin + path : path
    },
    supportSocketUrl(conversationId, pageOrigin) {
      const url = new URL(origin || pageOrigin)
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
      url.pathname = '/ws/support/' + encodeURIComponent(conversationId) + '/'
      return url.href
    },
  }
}

export const { apiUrl, apiCredentials, apiAssetUrl, supportSocketUrl } =
  createApiEndpoints(import.meta.env?.VITE_API_BASE_URL)
