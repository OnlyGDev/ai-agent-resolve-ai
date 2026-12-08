import { useEffect, useRef, useState } from 'react'
import { accountRequest } from './accountApi.js'
import { supportTicketReviewPath } from './supportAccess.js'

export default function TicketReview({ conversationId, guest = false, onBack, onSubmitted, onTickets }) {
  const target = supportTicketReviewPath(conversationId, guest)
  const [draft, setDraft] = useState(null)
  const [email, setEmail] = useState('')
  const [emailValid, setEmailValid] = useState(false)
  const [categories, setCategories] = useState([])
  const [ticket, setTicket] = useState(null)
  const [zoho, setZoho] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState(false)
  const keyRef = useRef(null)
  const posting = useRef(false)
  const heading = useRef(null)
  useEffect(() => { heading.current?.focus() }, [])
  useEffect(() => {
    const ctrl = new AbortController()
    accountRequest(target, { signal: ctrl.signal }).then((payload) => {
      if (ctrl.signal.aborted) return
      if (payload.ticket) setTicket(payload.ticket)
      else {
        setDraft(payload.draft)
        setZoho(payload.zoho_enabled === true)
        setCategories(payload.categories)
      }
    }).catch((failure) => {
      if (!ctrl.signal.aborted) setError(failure.message)
    })
    return () => ctrl.abort()
  }, [target, attempt])

  async function submit(event) {
    event.preventDefault()
    if (posting.current || !draft?.summary.trim() || !draft.subject.trim() || (guest && !emailValid)) return
    // Generate a key on the first deliberate click. Retrying the same review
    // after a disconnect cannot file the same issue twice.
    keyRef.current ??= crypto.randomUUID()
    posting.current = true
    setBusy(true)
    setError('')
    try {
      const result = await accountRequest(target, { method: 'POST', data: {
        subject: draft.subject, summary: draft.summary, category: draft.category,
        ...(guest ? { email: email.trim() } : {}), request_key: keyRef.current, confirmation: 'submit', ...(zoho ? { zoho_consent: 'yes' } : {}),
      } })
      setTicket(result.ticket)
      onSubmitted()
    } catch (failure) {
      setError(failure.message)
    } finally {
      posting.current = false
      setBusy(false)
    }
  }

  function change(event) {
    const {name, value} = event.target
    setDraft((current) => ({ ...current, [name]: value }))
  }

  return <div className="sa-scroll sa-panel">
    <div className="sa-section-head"><h3 ref={heading} tabIndex={-1}>{ticket ? 'Support ticket' : 'Review your ticket'}</h3></div>
    {ticket ? <div className="sa-empty" role="status">
      <strong>{ticket.subject}</strong>
      <p>Reference: {ticket.reference} · {ticket.label}</p>
      <p>Your ticket is saved in Studio Shop and this chat has ended. No rating is needed.</p>
      {ticket.sync_state === 'synced' ? <p>Sent to Zoho Desk.</p> : ['queued', 'sending'].includes(ticket.sync_state) ? <p>Queued for Zoho Desk.</p> : ['failed', 'uncertain'].includes(ticket.sync_state) ? <p>The ticket is safe here. Its Zoho sync needs attention.</p> : null}
      {!guest && <button type="button" className="sa-outline" onClick={onTickets}>View tickets</button>}
    </div> : <>
      <p className="sa-section-copy">Edit these details before you submit. Nothing has been filed yet. Submitting ends this chat.</p>
      {zoho && <p className="sa-section-copy">Submitting sends these details and {guest ? 'the email you entered' : 'your account contact information'} to Studio Shop’s support team in Zoho Desk. It does not send the whole chat.</p>}
      {error && <p role="alert" className="sa-ticket-error">{error}</p>}
      {draft ? <form className="sa-ticket-form" onSubmit={submit}>
        {guest && <label>Email for your ticket<input name="email" type="email" autoComplete="email" value={email}
          onChange={(event) => {
            setEmail(event.currentTarget.value)
            setEmailValid(event.currentTarget.validity.valid)
          }} aria-describedby="guest-ticket-email-hint" maxLength={254} required disabled={busy}/></label>}
        {guest && <p id="guest-ticket-email-hint" className="sa-caption">Enter your email to enable Submit ticket.</p>}
        <label>Subject<input name="subject" value={draft.subject} onChange={change} maxLength={160} required disabled={busy}/></label>
        <label>Category<select name="category" value={draft.category} onChange={change} disabled={busy}>
          {categories.map(({ value, label }) => <option value={value} key={value}>{label}</option>)}
        </select></label>
        <label>What happened?<textarea name="summary" value={draft.summary} onChange={change} rows={5} maxLength={1500} required disabled={busy}/></label>
        <p className="sa-caption">Don’t include passwords, verification codes, or payment details.</p>
        <button type="submit" className={guest ? 'sa-primary sa-guest-ticket-submit' : 'sa-primary'} disabled={busy || !draft.subject.trim() || !draft.summary.trim() || (guest && !emailValid)}>{busy ? 'Submitting…' : 'Submit ticket'}</button>
      </form> : error ? <button type="button" className="sa-outline" onClick={() => { setError(''); setAttempt(attempt+1) }}>Try again</button>
        : <p role="status">Preparing the draft…</p>}
    </>}
    <button className="sa-link-button" type="button" disabled={busy} onClick={onBack}>‹ Back to chat</button>
  </div>
}
