const SUPPORT_CSRF_LIFETIME_MS = 5 * 60 * 1000

// In-memory only and scoped to the open, authenticated support panel.
export function createSupportSession(fetchToken, request, now = Date.now) {
  let cached = null
  let pending = null

  function reset() {
    cached = null
    pending?.controller.abort()
    pending = null
  }

  function warm() {
    if (cached && now() < cached.expiresAt) return Promise.resolve(cached.token)
    if (pending) return pending.promise
    const controller = new AbortController()
    const job = { controller, promise: null }
    pending = job
    const timer = setTimeout(() => controller.abort(), 8000)
    job.promise = Promise.resolve().then(() => fetchToken(controller.signal)).then((token) => {
      if (pending !== job || controller.signal.aborted) throw new Error('Secure chat session expired. Try again.')
      cached = { token, expiresAt: now() + SUPPORT_CSRF_LIFETIME_MS }
      return token
    }).finally(() => {
      clearTimeout(timer)
      if (pending === job) pending = null
    })
    return job.promise
  }

  return { warm, reset, async post(path, options) {
    const csrfToken = await warm()
    try {
      return await request(path, { ...options, method: 'POST', csrfToken })
    } catch (failure) {
      // Refresh on the next explicit send, but don't silently replay a POST.
      if (failure.status === 401 || failure.status === 403) reset()
      throw failure
    }
  } }
}
