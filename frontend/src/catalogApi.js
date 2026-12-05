import { apiUrl } from './apiEndpoints.js'

const MAX_CATALOG_PAGES = 20

export async function fetchCatalogList(path, signal, fetcher = fetch) {
  const [pathname, search] = path.split('?', 2)
  const params = new URLSearchParams(search)
  const rows = []
  for (let page = 1; page <= MAX_CATALOG_PAGES; page += 1) {
    params.set('page', String(page))
    // Build every request from the configured API and original filters.
    const response = await fetcher(apiUrl(pathname + '?' + params), {
      signal,
      credentials: 'omit',
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    })
    if (!response.ok) throw new Error('Catalog unavailable')
    const data = await response.json()
    if (!Array.isArray(data?.results) || (data.next !== null && typeof data.next !== 'string')) {
      throw new Error('Invalid catalog response')
    }
    rows.push(...data.results)
    if (data.next === null) return rows
  }
  throw new Error('Catalog pagination did not finish')
}
