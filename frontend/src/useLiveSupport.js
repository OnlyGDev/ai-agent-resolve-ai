import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { accountRequest, fetchAccountCsrf } from './accountApi.js'
import { supportSocketUrl } from './apiEndpoints.js'
import { createTranscriptLoader } from './supportTranscript.js'
import { createSupportSession } from './supportSession.js'
import { supportConversationPath as path } from './supportAccess.js'

export function useLiveSupport(open, id, browseOnly = false) {
  const [state, setState] = useState({ mode: 'loading', chats: [], tickets: [] })
  const [details, setDetails] = useState({})
  const [transcriptError, setTranscriptError] = useState(null)
  const [transcriptReload, setTranscriptReload] = useState(0)
  const guest = state.mode === 'guest-live'
  const chatAvailable = guest || state.mode === 'live'
  const detail = details[(guest ? 'guest:' : 'customer:') + id] ?? null
  const [busy, setBusy] = useState(false)
  const [outgoing, setOutgoing] = useState(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const locking = useRef(false)
  const panelRevision = useRef(0)
  const launch = useRef(null)
  const pending = useRef(null)
  const chatSession = useMemo(() => createSupportSession(fetchAccountCsrf, accountRequest), [])

  const save = useCallback((payload, guestScope) => {
    const key = (guestScope ? 'guest:' : 'customer:') + payload.conversation.id
    setDetails((before) => before[key]?.conversation.updated_at > payload.conversation.updated_at ?
      before : { ...before, [key]: payload })
    setTranscriptError((before) => before?.id === payload.conversation.id && before?.guest === guestScope ? null : before)
  }, [])

  useEffect(() => {
    if (!open || browseOnly) return
    const ctrl = new AbortController()
    async function load() {
      let mode = 'live'
      let result
      try {
        result = await accountRequest(path(), { signal: ctrl.signal })
      } catch (failure) {
        if (failure.status !== 401 || ctrl.signal.aborted) throw failure
        mode = 'guest-live'
        result = await accountRequest(path(null, true), { signal: ctrl.signal })
      }
      if (ctrl.signal.aborted) return
      setState((old) => ({ ...old, mode, chats: result.conversations, latestOpen: result.latest_open,
        enabled: result.ai_enabled, ...(mode === 'guest-live' ? { tickets: [] } : {}) }))
      if (mode !== 'live') return
      try {
        const { tickets } = await accountRequest('/api/support/tickets/', { signal: ctrl.signal })
        if (!ctrl.signal.aborted) setState((old) => ({ ...old, tickets }))
      } catch {
        if (!ctrl.signal.aborted) setState((old) => ({ ...old, tickets: null }))
      }
    }
    load().catch(() => {
      if (!ctrl.signal.aborted) setState({ mode: 'error', chats: [], tickets: [] })
    })
    return () => ctrl.abort()
  }, [open, reload, browseOnly])

  useEffect(() => {
    if (!open || browseOnly || !chatAvailable) return
    chatSession.warm().catch(() => {}) // The next send can still fetch a fresh token.
    return () => chatSession.reset()
  }, [open, browseOnly, state.mode, chatAvailable, chatSession])

  useEffect(() => {
    if (!open || !chatAvailable || !id) return
    let guestRefresh
    const loader = createTranscriptLoader({
      request: (signal) => accountRequest(path(id, guest), { signal }),
      onPayload: (payload) => {
        save(payload, guest)
        clearTimeout(guestRefresh)
        // Guests do not open the account-only socket. If a tab resumes a
        // pending reply (or a response was lost), recheck its own transcript.
        if (guest && payload.messages.some(({ state }) => state === 'processing')) {
          guestRefresh = setTimeout(() => loader.refresh(), 3000)
        }
      },
      onFailure: (failure) => {
        if ([401, 403, 404].includes(failure?.status)) {
          setDetails((before) => {
            const next = { ...before }
            delete next[(guest ? 'guest:' : 'customer:') + id]
            return next
          })
        }
        setTranscriptError({ id, guest })
        if ([401, 403].includes(failure?.status)) setReload((value) => value + 1)
      },
    })
    loader.refresh()
    // A socket notice is a hint, not a prerequisite for loading the transcript.
    // Its initial message can arrive while the first HTTP read is still in flight.
    let socket
    try {
      if (!guest) socket = new WebSocket(supportSocketUrl(id, window.location.origin))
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
      clearTimeout(guestRefresh)
      loader.dispose()
    }
  }, [open, chatAvailable, guest, id, save, transcriptReload])

  async function start(orderId, topic) {
    if (locking.current) return null
    locking.current = true
    setBusy(true)
    setError('')
    const revision = panelRevision.current
    const kind = String(guest) + ':' + (orderId ?? '') + ':' + (topic?.id ?? '')
    if (launch.current?.kind !== kind) launch.current = { kind, key: crypto.randomUUID() }
    try {
      const payload = await chatSession.post(path(null, guest), {
        data: { start_key: launch.current.key, ...(!guest && orderId ? { order_id: orderId } : {}) } })
      if (panelRevision.current !== revision) return null
      launch.current = null
      save(payload, guest)
      setState((old) => old.mode !== (guest ? 'guest-live' : 'live') ? old : ({ ...old, chats: [payload.conversation, ...old.chats.filter((row) => row.id !== payload.conversation.id)], latestOpen: payload.conversation }))
      return payload.conversation.id
    } catch (failure) {
      if (panelRevision.current === revision) {
        setError(failure.message)
        if ([401, 403].includes(failure?.status)) setReload((value) => value + 1)
      }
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
    const revision = panelRevision.current
    try {
      // Retry the same client message key after a lost HTTP response.
      if (!retryId && (pending.current?.chatId !== chatId || pending.current?.text !== text)) {
        pending.current = { chatId, text, key: crypto.randomUUID() }
      }
      if (!retryId) setOutgoing({ ...pending.current })
      const guestRetry = guest && retryId && details['guest:' + chatId]?.messages.find((row) =>
        row.id === retryId && row.role === 'customer')
      if (guest && retryId && (!guestRetry || !guestRetry.client_message_id)) return false
      const url = path(chatId, guest) + 'messages/' + (retryId && !guest ? retryId + '/retry/' : '')
      const data = guestRetry ? { client_message_id: guestRetry.client_message_id, message: guestRetry.text }
        : retryId ? {} : { client_message_id: pending.current.key, message: text }
      const payload = await chatSession.post(url, { data })
      if (panelRevision.current !== revision) return false
      save(payload, guest)
      if (guest && payload.messages.some(({ state }) => state === 'processing')) {
        setTranscriptReload((value) => value + 1)
      }
      pending.current = null
      setReload((value) => value + 1)
      return true
    } catch (failure) {
      if (panelRevision.current === revision) {
        setError(failure.message)
        if ([401, 403].includes(failure?.status)) setReload((value) => value + 1)
      }
      return false
    } finally {
      locking.current = false
      setBusy(false)
      setOutgoing(null)
    }
  }

  async function feedback(chatId, action, score) {
    if (guest || locking.current) return false
    locking.current = true
    setBusy(true)
    setError('')
    const revision = panelRevision.current
    try {
      const data = { action, ...(score ? { rating: String(score) } : {}) }
      const payload = await chatSession.post(path(chatId) + 'feedback/', { data })
      if (panelRevision.current !== revision) return false
      save(payload, false)
      setReload((value) => value + 1)
      return true
    } catch (failure) {
      if (panelRevision.current === revision) {
        setError(failure.message)
        if ([401, 403].includes(failure?.status)) setReload((value) => value + 1)
      }
      return false
    } finally {
      locking.current = false
      setBusy(false)
    }
  }

  return { ...state, mode: browseOnly ? 'demo' : state.mode, detail, busy, outgoing, error, start, send, feedback,
    transcriptFailed: transcriptError?.id === id && transcriptError?.guest === guest,
    clearTranscriptError: () => setTranscriptError(null),
    retryTranscript: () => {
      setTranscriptError(null)
      setTranscriptReload((value) => value + 1)
    },
    refreshChat: (id) => {
    const revision = panelRevision.current
    accountRequest(path(id, guest)).then((payload) => {
      if (panelRevision.current === revision) save(payload, guest)
    }).catch((failure) => {
      if (panelRevision.current === revision) setError(failure.message)
    })
  }, reset: () => {
    panelRevision.current++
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
