import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { accountRequest, fetchAccountCsrf } from './accountApi.js'
import { supportSocketUrl } from './apiEndpoints.js'
import { createTranscriptLoader } from './supportTranscript.js'
import { createSupportSession } from './supportSession.js'
const root = '/api/support/'
const path = (id) => root + 'conversations/' + id + '/'

export function useLiveSupport(open, id, browseOnly = false) {
  const [state, setState] = useState({ mode: 'loading', chats: [], tickets: [] })
  const [details, setDetails] = useState({})
  const [transcriptError, setTranscriptError] = useState(null)
  const [transcriptReload, setTranscriptReload] = useState(0)
  const detail = details[id] ?? null
  const [busy, setBusy] = useState(false)
  const [outgoing, setOutgoing] = useState(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const locking = useRef(false)
  const launch = useRef(null)
  const pending = useRef(null)
  const chatSession = useMemo(() => createSupportSession(fetchAccountCsrf, accountRequest), [])

  const save = useCallback((payload) => {
    const key = payload.conversation.id
    setDetails((before) => before[key]?.conversation.updated_at > payload.conversation.updated_at ?
      before : { ...before, [key]: payload })
    setTranscriptError((before) => before?.id === key ? null : before)
  }, [])

  useEffect(() => {
    if (!open || browseOnly) return
    const ctrl = new AbortController()
    accountRequest(root + 'conversations/', { signal: ctrl.signal }).then((result) => {
      if (ctrl.signal.aborted) return
      setState((old) => ({ ...old, mode: 'live', chats: result.conversations, latestOpen: result.latest_open, enabled: result.ai_enabled }))
      accountRequest(root + 'tickets/', { signal: ctrl.signal }).then(({ tickets }) => {
        if (!ctrl.signal.aborted) setState((old) => ({ ...old, tickets }))
      }).catch(() => {
        if (!ctrl.signal.aborted) setState((old) => ({ ...old, tickets: null }))
      })
    }).catch((failure) => {
      if (!ctrl.signal.aborted) setState({ mode: failure.status === 401 ? 'guest' : 'error', chats: [], tickets: [] })
    })
    return () => ctrl.abort()
  }, [open, reload, browseOnly])

  useEffect(() => {
    if (!open || browseOnly || state.mode !== 'live') return
    chatSession.warm().catch(() => {}) // The next send can still fetch a fresh token.
    return () => chatSession.reset()
  }, [open, browseOnly, state.mode, chatSession])

  useEffect(() => {
    if (!open || state.mode !== 'live' || !id) return
    const loader = createTranscriptLoader({
      request: (signal) => accountRequest(path(id), { signal }),
      onPayload: save,
      onFailure: (failure) => {
        if ([401, 403, 404].includes(failure?.status)) {
          setDetails((before) => {
            const next = { ...before }
            delete next[id]
            return next
          })
        }
        setTranscriptError({ id })
      },
    })
    loader.refresh()
    // A socket notice is a hint, not a prerequisite for loading the transcript.
    // Its initial message can arrive while the first HTTP read is still in flight.
    let socket
    try {
      socket = new WebSocket(supportSocketUrl(id, window.location.origin))
    } catch {
      // HTTP and manual retry remain available without a socket.
    }
    const onNotice = (event) => {
      try {
        const notice = JSON.parse(event.data)
        if (notice.type === 'conversation.changed' && typeof notice.revision === 'string') loader.refresh(notice.revision)
      } catch {
        // Ignore malformed notices; the socket carries no transcript data.
      }
    }
    socket?.addEventListener('message', onNotice)
    return () => {
      socket?.removeEventListener('message', onNotice)
      socket?.close()
      loader.dispose()
    }
  }, [open, state.mode, id, save, transcriptReload])

  async function start(orderId, topic) {
    if (locking.current) return null
    locking.current = true
    setBusy(true)
    setError('')
    const kind = (orderId ?? '') + ':' + (topic?.id ?? '')
    if (launch.current?.kind !== kind) launch.current = { kind, key: crypto.randomUUID() }
    try {
      const payload = await chatSession.post(root + 'conversations/', {
        data: { start_key: launch.current.key, ...(orderId ? { order_id: orderId } : {}) } })
      launch.current = null
      save(payload)
      setState((old) => ({ ...old, chats: [payload.conversation, ...old.chats.filter((row) => row.id !== payload.conversation.id)], latestOpen: payload.conversation }))
      return payload.conversation.id
    } catch (failure) {
      setError(failure.message)
      return null
    } finally {
      locking.current = false
      setBusy(false)
    }
  }

  async function send(chatId, text, retryId) {
    if (locking.current) return false
    locking.current = true
    setBusy(true)
    setError('')
    try {
      // Retry the same client message key after a lost HTTP response.
      if (!retryId && (pending.current?.chatId !== chatId || pending.current?.text !== text)) {
        pending.current = { chatId, text, key: crypto.randomUUID() }
      }
      if (!retryId) setOutgoing({ ...pending.current })
      const url = path(chatId) + 'messages/' + (retryId ? retryId + '/retry/' : '')
      const data = retryId ? {} : { client_message_id: pending.current.key, message: text }
      save(await chatSession.post(url, { data }))
      pending.current = null
      setReload((value) => value + 1)
      return true
    } catch (failure) {
      setError(failure.message)
      return false
    } finally {
      locking.current = false
      setBusy(false)
      setOutgoing(null)
    }
  }

  async function feedback(chatId, action, score) {
    if (locking.current) return false
    locking.current = true
    setBusy(true)
    setError('')
    try {
      const data = { action, ...(score ? { rating: String(score) } : {}) }
      save(await chatSession.post(path(chatId) + 'feedback/', { data }))
      setReload((value) => value + 1)
      return true
    } catch (failure) {
      setError(failure.message)
      return false
    } finally {
      locking.current = false
      setBusy(false)
    }
  }

  return { ...state, mode: browseOnly ? 'guest' : state.mode, detail, busy, outgoing, error, start, send, feedback,
    transcriptFailed: transcriptError?.id === id,
    clearTranscriptError: () => setTranscriptError(null),
    retryTranscript: () => {
      setTranscriptError(null)
      setTranscriptReload((value) => value + 1)
    },
    refreshChat: (id) => {
    accountRequest(path(id)).then(save).catch((failure) => setError(failure.message))
  }, reset: () => {
    setError('')
    setState({ mode: 'loading', chats: [], tickets: [] })
    setDetails({})
    setTranscriptError(null)
    setOutgoing(null)
    chatSession.reset()
    pending.current = null
    launch.current = null
  }, retryLoad: () => setReload((value) => value + 1) }
}
