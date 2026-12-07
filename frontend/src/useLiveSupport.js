import { useCallback, useEffect, useRef, useState } from 'react'
import { accountRequest } from './accountApi.js'
import { supportSocketUrl } from './apiEndpoints.js'
const root = '/api/support/'
const path = (id) => root + 'conversations/' + id + '/'

export function useLiveSupport(open, id, browseOnly = false) {
  const [state, setState] = useState({ mode: 'loading', chats: [], tickets: [] })
  const [detail, setDetail] = useState(null)
  const [busy, setBusy] = useState(false)
  const [outgoing, setOutgoing] = useState(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const locking = useRef(false)
  const launch = useRef(null)
  const pending = useRef(null)

  const save = useCallback((payload) => {
    setDetail((before) => before?.conversation.id === payload.conversation.id &&
      before.conversation.updated_at > payload.conversation.updated_at ? before : payload)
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
    if (!open || state.mode !== 'live' || !id) return
    let reading
    const refresh = () => {
      reading?.abort()
      const ctrl = new AbortController()
      reading = ctrl
      accountRequest(path(id), { signal: ctrl.signal }).then((payload) => {
        if (!ctrl.signal.aborted) save(payload)
      }).catch((failure) => {
        if (!ctrl.signal.aborted) setError(failure.message)
      })
    }
    refresh()
    // This socket carries only a change notice. Read the actual transcript
    // through the same authenticated API used on page refresh.
    const socket = new WebSocket(supportSocketUrl(id, window.location.origin))
    socket.addEventListener('message', refresh)
    return () => { socket.removeEventListener('message', refresh); socket.close(); reading?.abort() }
  }, [open, state.mode, id, save])

  async function start(orderId, topic) {
    if (locking.current) return null
    locking.current = true
    setBusy(true)
    setError('')
    const kind = (orderId ?? '') + ':' + (topic?.id ?? '')
    if (launch.current?.kind !== kind) launch.current = { kind, key: crypto.randomUUID() }
    try {
      const payload = await accountRequest(root + 'conversations/', { method: 'POST',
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
      save(await accountRequest(url, { method: 'POST', data }))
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
      save(await accountRequest(path(chatId) + 'feedback/', { method: 'POST', data }))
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

  return { ...state, mode: browseOnly ? 'guest' : state.mode, detail, busy, outgoing, error, start, send, feedback, refreshChat: (id) => {
    accountRequest(path(id)).then(save).catch((failure) => setError(failure.message))
  }, reset: () => {
    setError('')
    setState({ mode: 'loading', chats: [], tickets: [] })
    setDetail(null)
    setOutgoing(null)
    pending.current = null
    launch.current = null
  }, retryLoad: () => setReload((value) => value + 1) }
}
