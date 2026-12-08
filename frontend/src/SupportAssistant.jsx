import { apiUrl } from './apiEndpoints.js'
import { useBackdropDismiss } from './useBackdropDismiss.js'
import { useEffect, useRef, useState } from 'react'
import {
  activeSupportTickets, cleanSupportMessage, demoSupportTickets, maxMessageLength, supportReply, supportTopics,
} from './supportDemo.js'
import { useLiveSupport } from './useLiveSupport.js'
import { visibleSupportMessages } from './supportOutgoing.js'
import { liveStorefrontHref, supportAccess } from './supportAccess.js'
import TicketReview from './TicketReview.jsx'
import { wantsTicketReview } from './ticketIntent.js'
import './support-assistant.css'

const tabs = [
  { id: 'home', label: 'Home', icon: 'M3 10 12 3l9 7M5 9v11h5v-6h4v6h5V9' },
  { id: 'messages', label: 'Messages', icon: 'M4 5h16v11H9l-5 4zM8 9h8m-8 3h5' },
  { id: 'tickets', label: 'Tickets', icon: 'M3 7h18v3a2 2 0 0 0 0 4v3H3v-3a2 2 0 0 0 0-4zM15 8v2m0 4v2' },
]

function Icon({ path }) {
  return <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={path}/></svg>
}

const intro = 'Hi! How can I help you today?'
const wave = <span aria-hidden="true" className="sa-emoji">👋</span>


function ChatFeedback({ phase, rating, working, onFeedback, onNewChat, onReview, guest }) {
  if (phase === 'closed') return <div className="sa-wrapup" role="status">
    <strong>{rating ? 'Chat ended · ' + rating + '/5' : 'Chat ended · Ticket submitted'}</strong><p>{rating ? 'Your transcript is read-only.' : (guest ? 'Keep your ticket reference. There’s no rating for this chat.' : 'Follow the issue from Tickets. There’s no rating for this chat.')}</p>
    {guest && !rating && <button className="sa-outline" type="button" onClick={onReview}>View ticket reference</button>}
    <button className="sa-outline" type="button" onClick={onNewChat} disabled={working}>Start a new chat</button>
  </div>
  if (phase === 'rating') return <div className="sa-wrapup">
    <strong>How would you rate this chat?</strong><p>Choose a star to submit your rating and end the conversation.</p>
    <div className="sa-stars" role="group" aria-label="Rate the support chat">
      {[1, 2, 3, 4, 5].map((value) => <button key={value} type="button" aria-label={`Rate ${value} out of 5 stars and end chat`}
        onClick={() => onFeedback('rate', value)} disabled={working}>
        <span aria-hidden="true">★</span><small aria-hidden="true">{value}</small>
      </button>)}
    </div>
    <button className="sa-link-button" type="button" disabled={working} onClick={() => onFeedback('more')}>Keep chatting instead</button>
  </div>
  if (phase === 'followup') return <div className="sa-followup" role="group" aria-label="Do you need more help?">
    <button className="sa-outline" type="button" disabled={working} onClick={() => onFeedback('done')}>No, thanks</button>
    <button className="sa-outline" type="button" disabled={working} onClick={() => onFeedback('more')}>I need more help</button>
  </div>
  return null
}

function SupportChat({ chat, onSend, onBack, onRetry, onReview, onFeedback, onNewChat, live, guest, signInHref, aiEnabled, busy }) {
  const transcript = useRef(null)
  const header = useRef(null)
  const [draft, setDraft] = useState('')
  useEffect(() => { header.current?.focus() }, [])
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [chat.messages.length])
  async function sendDraft(event) {
    event.preventDefault()
    if (working || !cleanSupportMessage(draft)) return
    const submitted = draft
    const last = chat.messages.at(-1)
    if (live && wantsTicketReview(submitted, last?.offers_ticket)) { onReview(); return }
    setDraft('')
    if (!await onSend(submitted)) setDraft((current) => current || submitted)
  }
  const working = busy || (live && chat.messages.some(({ state }) => state === 'processing'))
  const phase = live ? chat.feedbackState : 'active'
  const locked = working || (live && !aiEnabled && phase === 'active')
  const hasAnswer = live && chat.messages.some(({ role, reply_to }) => role === 'assistant' && reply_to)
  return <>
    <div className="sa-chat-header">
      <button type="button" className="sa-link-button" onClick={onBack}>‹ All messages</button>
      <h3 ref={header} tabIndex={-1}>Resolve AI chat</h3>
    </div>
    <div className="sa-transcript" ref={transcript} role="log" aria-label="Support conversation" tabIndex={0}>
      {!live && <div className="sa-message"><span>Resolve AI</span><p>{wave}{intro}</p></div>}
      {chat.messages.map(({ id, role, reply_to, author, text, link, state, requires_sign_in, citations = [] }, index) => <div className={author === 'You' ? 'sa-message sa-customer' : 'sa-message'} key={id ?? index}>
          <span>{author}</span><p>{live && role === 'assistant' && !reply_to ? wave : null}{text}</p>{link && <a href={link.href}>{link.label} <span aria-hidden="true">↗</span></a>}
          {guest && role === 'assistant' && requires_sign_in && <a href={signInHref}>Sign in to check an order <span aria-hidden="true">↗</span></a>}
          {role === 'assistant' && citations.filter(({ path, label }) => typeof label === 'string' &&
            (path === '/api/support/help/' || /^\/api\/support\/help\/[a-z-]+\/#[-a-z]+$/.test(path))).map(({ path, label }) => (
            <a key={path} href={apiUrl(path)} target="_blank" rel="noopener noreferrer">Source: {label} <span aria-hidden="true">↗</span></a>
          ))}
          {state === 'failed' && <p>Resolve AI couldn’t reply. {phase === 'active' && chat.lastTurn === id && <button type="button" className="sa-link-button" disabled={locked} onClick={() => onRetry(id)}>Retry reply</button>}</p>}
        </div>)}
        {working && <p role="status">Resolve AI is replying…</p>}
    </div>
    <div className="sa-tools">
      <ChatFeedback phase={phase} rating={chat.rating} working={working} onFeedback={onFeedback} onNewChat={onNewChat} onReview={onReview} guest={guest}/>
      {(phase === 'active' || phase === 'followup') && <>
      {!guest && hasAnswer && phase === 'active' && <button type="button" className="sa-outline sa-review-link" disabled={working} onClick={() => onFeedback('resolved')}>That fixed it</button>}
      {live && phase === 'active' && <button type="button" className={'sa-outline sa-review-link' + (chat.messages.at(-1)?.offers_ticket ? ' sa-review-offered' : '')}
        disabled={busy} onClick={onReview}>Review a support ticket</button>}
      <div className="sa-topics" role="group" aria-label="Suggested topics">
        {phase === 'active' && supportTopics.filter(({ id }) => (!live || id !== 'team') && (!guest || id !== 'tracking')).map(({ id, label, question, emoji }) => <button type="button" key={id} disabled={locked} onClick={() => onSend(question, id)}><span className="sa-emoji" aria-hidden="true">{emoji}</span>{label}</button>)}
      </div>
      <form className="sa-compose" onSubmit={sendDraft}>
        <label className="sa-hidden" htmlFor="studio-assistant-message">{live ? 'Your message' : 'Your demo message'}</label>
        <input id="studio-assistant-message" placeholder={live ? 'Type your message…' : 'Type a demo message…'} maxLength={maxMessageLength} autoComplete="off" value={draft} onChange={(event) => setDraft(event.target.value)}/>
        <button type="submit" disabled={working || !cleanSupportMessage(draft) || (locked && !wantsTicketReview(draft, chat.messages.at(-1)?.offers_ticket))}>Send</button>
      </form>
      <p className="sa-caption">{live && !aiEnabled && phase === 'active' ? 'AI replies are off. You can still review and submit a ticket.' : 'Please don’t enter passwords or payment details.'}</p>
      </>}
    </div>
  </>
}

export default function SupportAssistant({ dialogRef, order }) {
  const backdropDismiss = useBackdropDismiss()
  const [selectedTab, setTab] = useState('home')
  const [chats, setChats] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [review, setReview] = useState(false)
  const [showSample, setShowSample] = useState(false)
  const [isOpen, setIsOpen] = useState(false)
  const { browseOnly, signInHref } = supportAccess(window.location.origin)
  const server = useLiveSupport(isOpen, activeId, browseOnly)
  const live = server.mode === 'live'
  const guest = server.mode === 'guest-live'
  const tab = guest && selectedTab === 'tickets' ? 'home' : selectedTab
  const demo = server.mode === 'demo'
  const connected = live || guest
  const ready = connected || demo
  const shownTabs = live || demo ? tabs : tabs.slice(0, 2)
  const tabRefs = useRef({})
  const messagesTabHeading = useRef(null)
  const list = connected ? server.chats : chats
  const isOpenChat = (row) => row && row.feedback_state !== 'closed' &&
    !(server.detail?.conversation.id === row.id && server.detail.conversation.feedback_state === 'closed')
  const resumable = ready ? (connected && isOpenChat(server.latestOpen) ? server.latestOpen : list.find(isOpenChat)) : null
  const payload = server.detail?.conversation.id === activeId ? server.detail : null
  const visibleOrderId = live ? (activeId ? payload?.conversation.order_id : order?.id) : null
  const chat = connected ? payload && { id: activeId, feedbackState: payload.conversation.feedback_state ?? 'active', rating: payload.conversation.rating, lastTurn: payload.messages.filter((m) => m.role === 'customer').at(-1)?.id,
    messages: visibleSupportMessages(payload.messages, activeId, server.outgoing).map((m) => ({ ...m, author: m.role === 'customer' ? 'You' : 'Resolve AI' })) }
    : chats.find(({ id }) => id === activeId)
  const tickets = live ? server.tickets ?? [] : showSample ? activeSupportTickets(demoSupportTickets) : []

  function showTab(next) {
    if (next === 'tickets' && live) server.retryLoad()
    setReview(false)
    setActiveId(null)
    setTab(next)
  }

  function moveTab(event, current) {
    const i = shownTabs.findIndex(({ id }) => id === current)
    const idx = { ArrowRight: (i + 1) % shownTabs.length, ArrowLeft: (i + shownTabs.length - 1) % shownTabs.length, Home: 0, End: shownTabs.length - 1 }[event.key]
    if (idx === undefined) return
    event.preventDefault()
    showTab(shownTabs[idx].id)
    tabRefs.current[shownTabs[idx].id]?.focus()
  }

  function turn(text, topic) {
    return [{ text, author: 'You' }, { ...supportReply(topic, order), author: 'Resolve AI' }]
  }

  async function startChat(topic) {
    if (!ready) return
    if (connected) {
      const id = await server.start(live ? order?.id : undefined, topic)
      if (!id) return
      openChat(id)
      if (topic?.id === 'issue' && !server.enabled) setReview(true)
      else if (topic && server.enabled) await server.send(id, topic.question)
      return
    }
    const id = crypto.randomUUID()
    const title = topic?.question ?? 'New demo chat'
    const messages = topic ? turn(topic.question, topic.id) : []
    setChats((current) => [{ id, title, messages }, ...current])
    setActiveId(id)
    setTab('messages')
  }

  function send(text, topic) {
    const clean = cleanSupportMessage(text)
    if (!clean) return false
    if (connected) return server.send(activeId, clean)
    setChats((current) => {
      const match = current.find(({ id }) => id === activeId)
      if (!match) return current
      const updated = { ...match, title: match.messages.length ? match.title : clean, messages: [...match.messages, ...turn(clean, topic)] }
      return [updated, ...current.filter(({ id }) => id !== activeId)]
    })
    return true
  }

  function openChat(id) {
    server.clearTranscriptError()
    setReview(false)
    setActiveId(id)
    setTab('messages')
  }

  function backToMessages() {
    setReview(false)
    setActiveId(null)
    requestAnimationFrame(() => messagesTabHeading.current?.focus())
  }

  return <dialog className="studio-assistant" ref={dialogRef} {...backdropDismiss} aria-labelledby="studio-assistant-title" aria-describedby="studio-assistant-notice" onToggle={(event) => { if (event.currentTarget.open) setIsOpen(true) }} onClose={() => { setIsOpen(false); server.reset(); showTab('home') }}>
    <div className="sa-shell">
      <header className="sa-header">
        <span className="sa-mark" aria-hidden="true">✦</span>
        <div><p className="sa-eyebrow">STUDIO SHOP · RESOLVE AI</p><h2 id="studio-assistant-title">Support assistant</h2></div>
        <form method="dialog"><button type="submit" className="sa-close" aria-label="Close support assistant">×</button></form>
      </header>
      <nav className="sa-tablist" role="tablist" aria-label="Support sections">
        {shownTabs.map(({ id, label, icon }) => <button type="button" role="tab" id={'sa-tab-' + id} key={id}
          aria-selected={tab === id} aria-controls={'sa-panel-' + id} tabIndex={tab === id ? 0 : -1}
          ref={(node) => { tabRefs.current[id] = node }} onClick={() => showTab(id)} onKeyDown={(event) => moveTab(event, id)}>
          <Icon path={icon}/>{label}
        </button>)}
      </nav>
      <p className="sa-notice" id="studio-assistant-notice"><strong>{guest ? 'Guest support' : demo ? 'Demo mode' : 'Studio Shop'}</strong> <span>{connected ? (server.enabled ? (guest ? 'Some questions may be processed by OpenAI.' : 'AI chat messages are processed by OpenAI.') : 'AI replies are off. Ticket review is available.') : demo ? 'Sample chats aren’t saved. Open the live storefront for guest support.' : 'Opening support…'}</span></p>
      {server.mode === 'error' && <p className="sa-notice" role="alert">Support couldn’t load. <button type="button" className="sa-link-button" onClick={server.retryLoad}>Try again</button></p>}
      {server.error && <p className="sa-notice" role="alert">{server.error}</p>}
      {visibleOrderId && <p className="sa-context"><span>DEMO ORDER</span><a href={'/account/orders/' + visibleOrderId + '/tracking'}><strong>#{visibleOrderId.slice(0, 8).toUpperCase()}</strong> · Track order</a></p>}

      <section id="sa-panel-home" role="tabpanel" aria-labelledby="sa-tab-home" className="sa-panel sa-scroll" hidden={tab !== 'home'}>
        <div className="sa-welcome">
          <p className="sa-section-kicker">STUDIO SHOP SUPPORT</p>
          <h3>{wave}{intro}</h3>
          <p>{guest && !resumable ? 'Ask about ordering, signing in, or using Studio Shop. For help with a specific order, sign in first.' : resumable ? 'Pick up where you left off, or start a new chat for a different issue.' : 'Start a conversation with Resolve AI.'}</p>
          <div className="sa-home-actions">
            {demo && <a className="sa-primary sa-action-link" href={liveStorefrontHref}>Open the live storefront <span aria-hidden="true">↗</span></a>}
            {resumable && <button type="button" className={connected ? 'sa-primary' : 'sa-outline'} disabled={server.busy} onClick={() => openChat(resumable.id)}>{connected ? 'Resume latest chat' : 'Resume sample chat'} <span aria-hidden="true">↗</span></button>}
            <button type="button" className={demo || resumable ? 'sa-outline' : 'sa-primary'} disabled={!ready || server.busy} onClick={() => startChat()}>{demo ? 'Try a sample chat' : 'Start a chat'}{connected && !resumable && <span aria-hidden="true"> ↗</span>}</button>
            {guest && <a className="sa-outline sa-action-link" href={signInHref}>Sign in to check an order</a>}
          </div>
        </div>
        {(live || demo) && <><h4 className="sa-list-title">Your activity</h4>
        <div className="sa-activity">
          <button type="button" className="sa-row" onClick={() => { showTab('tickets'); tabRefs.current.tickets?.focus() }}>
            <Icon path={tabs[2].icon}/><span><strong>Open tickets</strong><small>{tickets.length ? (live ? tickets.length + ' active' : 'Sample tickets shown') : 'No open tickets'}</small></span><span aria-hidden="true">›</span>
          </button>
        </div></>}
      </section>

      <section id="sa-panel-messages" role="tabpanel" aria-labelledby="sa-tab-messages" className={'sa-panel ' + (chat || review ? 'sa-chat-panel' : 'sa-scroll')} hidden={tab !== 'messages'}>
        {tab === 'messages' && (review && connected && activeId ? <TicketReview key={activeId} conversationId={activeId} guest={guest} onBack={() => setReview(false)} onSubmitted={() => { server.refreshChat(activeId); server.retryLoad() }} onTickets={() => showTab('tickets')}/> : chat ? <SupportChat key={chat.id} chat={chat} onSend={send} onBack={backToMessages} onReview={() => setReview(true)} onFeedback={(action, score) => server.feedback(chat.id, action, score)} onNewChat={() => startChat()} live={connected} guest={guest} signInHref={signInHref} aiEnabled={server.enabled} busy={server.busy} onRetry={(id) => server.send(chat.id, '', id)}/> : connected && activeId ? (server.transcriptFailed ? <div className="sa-empty">
            <p role="alert">Couldn’t load this conversation.</p>
            <button type="button" className="sa-outline" onClick={server.retryTranscript}>Retry conversation</button>
            <button type="button" className="sa-link-button" onClick={backToMessages}>Back to messages</button>
          </div> : <p role="status">Loading your conversation…</p>) : <>
          <div className="sa-section-head">
            <h3 ref={messagesTabHeading} tabIndex={-1}>Previous messages</h3>
            <button type="button" className="sa-outline" disabled={!ready || server.busy} onClick={() => startChat()}>{demo ? 'New sample chat' : 'New chat'}</button>
          </div>
          <p className="sa-section-copy">{guest ? 'Guest conversations in this browser.' : live ? 'Your recent saved conversations with Resolve AI.' : 'Demo chats from this page session. They reset when you leave or refresh.'}</p>
          {list.length ? <ul className="sa-list">{list.map(({ id, title, messages, feedback_state, rating }) => <li key={id}>
            <button type="button" className="sa-row" onClick={() => openChat(id)}>
              <Icon path={tabs[1].icon}/><span><strong>{title}</strong><small>{connected ? (feedback_state === 'closed' ? (rating ? 'Closed · ' + rating + '/5' : 'Closed · Ticket submitted') : 'Saved conversation') : (messages.length / 2) + (messages.length === 2 ? ' exchange' : ' exchanges')}</small></span><span aria-hidden="true">›</span>
            </button>
          </li>)}</ul> : <div className="sa-empty"><strong>No messages yet</strong><p>Start a chat and it’ll appear here.</p></div>}
        </>)}
      </section>

      <section id="sa-panel-tickets" role="tabpanel" aria-labelledby="sa-tab-tickets" className="sa-panel sa-scroll" hidden={(!live && !demo) || tab !== 'tickets'}>
        <div className="sa-section-head"><h3>Open tickets</h3></div>
        <p className="sa-section-copy">Only pending and in-progress requests appear here.</p>
        {tickets.length ? <ul className="sa-list" aria-label={live ? 'Your open tickets' : 'Sample open tickets'}>{tickets.map(({ id, reference, subject, label, sync_state }) => <li key={id} className="sa-ticket">
          <Icon path={tabs[2].icon}/><div><strong>{subject}</strong><small>{live ? reference : 'Sample ticket · ' + id}</small>{live && sync_state === 'synced' && <small>Sent to Zoho Desk</small>}{live && ['queued', 'sending'].includes(sync_state) && <small>Queued for Zoho Desk</small>}{live && ['failed', 'uncertain'].includes(sync_state) && <small>Zoho sync needs attention</small>}</div><span className="sa-status-pill">{label}</span>
        </li>)}</ul> : <div className="sa-empty"><strong>No open tickets</strong><p>{live ? (server.tickets === null ? 'Tickets couldn’t load.' : 'No active requests in your account.') : 'Ticket submission isn’t connected in this preview.'}</p></div>}
        {demo && <button type="button" className="sa-outline" onClick={() => setShowSample(!showSample)}>{showSample ? 'Hide sample ticket' : 'Preview a sample ticket'}</button>}
      </section>
    </div>
  </dialog>
}
