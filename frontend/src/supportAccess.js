const BROWSE_ONLY_ORIGINS = new Set([
  'https://resolveai-4cb8b.web.app',
  'https://resolveai-4cb8b.firebaseapp.com',
])
const LIVE_STOREFRONT = 'https://resolveai.onlyg.dev'

export function supportAccess(pageOrigin) {
  const browseOnly = BROWSE_ONLY_ORIGINS.has(pageOrigin)
  return { browseOnly, signInHref: browseOnly ? LIVE_STOREFRONT + '/login' : '/login' }
}
