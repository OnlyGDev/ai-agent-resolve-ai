// The initial HTTP read must finish even if the socket reports a revision.
export function createTranscriptLoader({ request, onPayload, onFailure, timeoutMs = 8000 }) {
  let active = null
  let queued = ''
  let latest = ''
  let disposed = false

  function refresh(revision = '') {
    if (disposed || (revision && latest >= revision)) return
    if (active) {
      if (queued < revision) queued = revision
      return
    }
    const controller = new AbortController()
    const job = { controller, timer: null }
    active = job
    job.timer = setTimeout(() => {
      if (active !== job) return
      active = null
      queued = ''
      controller.abort()
      onFailure()
    }, timeoutMs)

    Promise.resolve().then(() => request(controller.signal)).then((payload) => {
      if (active !== job) return
      clearTimeout(job.timer)
      active = null
      latest = payload.conversation.updated_at
      const next = queued
      queued = ''
      onPayload(payload)
      if (next) refresh(next)
    }).catch((failure) => {
      if (active !== job) return
      clearTimeout(job.timer)
      active = null
      queued = ''
      onFailure(failure)
    })
  }

  return { refresh, dispose() {
    disposed = true
    if (active) {
      clearTimeout(active.timer)
      const { controller } = active
      active = null
      controller.abort()
    }
  } }
}
