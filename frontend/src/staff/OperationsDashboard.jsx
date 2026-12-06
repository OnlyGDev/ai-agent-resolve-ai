import { useEffect, useRef, useState } from 'react'
import { accountRequest } from '../accountApi.js'
import { isStaffNavigation } from './staffNavigation.js'
import { readStaffTheme, saveStaffTheme } from './staffTheme.js'
import './operations.css'

const api = '/api/staff/'
const pages = [
  { name: 'Overview', path: '/staff/', icon: '▦' },
  { name: 'Orders', path: '/staff/orders/', icon: '□' },
  { name: 'Products', path: '/staff/products/', icon: '◇' },
  { name: 'Support', path: '/staff/support/', icon: '◉' },
  { name: 'Integrations', path: '/staff/integrations/', icon: '⊕' },
]
const periods = {
  today: 'Today', yesterday: 'Yesterday', last_2_days: 'Last 2 days', last_7_days: 'Last 7 days',
  last_14_days: 'Last 14 days', last_30_days: 'Last 30 days', this_month: 'This month',
}
const prompts = ['How’s business today?', 'How were sales over the last two weeks?',
  'What needs my attention today?', 'What support tickets are open?', 'Do we need to restock any items?']
const money = (minor, currency) => new Intl.NumberFormat('en-US', { style: 'currency', currency })
  .format(minor / (10 ** new Intl.NumberFormat('en-US', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits))
const date = (value, zone = 'Africa/Lagos') => value
  ? new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: zone }).format(new Date(value)) : '—'
const dateLabel = (value) => date(value + 'T00:00:00Z', 'UTC')
const titleFor = (pathname) => pages.find((page) => page.path === pathname)?.name || 'Overview'
const route = () => window.location.pathname.replace(/\/?$/, '/')
const displayMoney = (sales, key) => sales.currencies.length
  ? sales.currencies.map((row) => money(row[key], row.currency)).join(' · ') : '—'

function Brand() {
  return <div className="ops-brand"><div className="ops-logo" aria-hidden="true">S</div><div><strong>Studio Shop</strong><small>Staff operations</small></div></div>
}

function ThemeSwitch({ theme, toggle }) {
  return <button className="ops-theme-toggle" type="button" aria-pressed={theme === 'dark'} onClick={toggle}>
    <span aria-hidden="true">{theme === 'dark' ? '☾' : '☀'}</span> Dark mode
  </button>
}

function SignIn({ onSignIn, theme, toggle }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      onSignIn(await accountRequest(api + 'session/', { method: 'POST',
        data: { email: String(fields.get('email')), password: String(fields.get('password')) } }))
    } catch (failure) {
      setError(failure.message)
    } finally { setBusy(false) }
  }
  return <main className="ops ops-login" data-ops-theme={theme}>
    <section className="ops-login-card"><div className="ops-login-top"><Brand/><ThemeSwitch theme={theme} toggle={toggle}/></div>
      <p className="ops-eyebrow">Restricted workspace</p>
      <h1>Admin sign-in</h1><p>Use your Studio Shop administrator account to view orders, sales, and support.</p>
      <form onSubmit={submit}>
        <label>Email address<input type="email" name="email" autoComplete="username" required/></label>
        <label>Password<input type="password" name="password" autoComplete="current-password" required/></label>
        {error && <p className="ops-alert" role="alert">{error}</p>}
        <button type="submit" className="ops-primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <a href="/">Back to Studio Shop</a>
    </section>
  </main>
}

function SalesCards({ sales }) {
  const rows = [
    ['Gross demo sales', displayMoney(sales, 'gross'), 'Items + shipping'],
    ['Item sales', displayMoney(sales, 'items'), 'Before shipping'],
    ['Shipping', displayMoney(sales, 'shipping'), 'Included in the total'],
    ['Orders placed', String(sales.orders), sales.cancelled + ' cancelled separately'],
  ]
  return <div className="ops-metrics">{rows.map(([label, amount, note]) =>
    <div className="ops-stat" key={label}><span>{label}</span><strong>{amount}</strong><small>{note}</small></div>)}</div>
}

function SalesTrend({ sales }) {
  const dateRows = [...new Set(sales.daily.map((row) => row.day))].map((day) => ({
    day, entries: sales.daily.filter((row) => row.day === day),
  }))
  const singleCurrency = sales.currencies.length === 1
  const max = Math.max(1, ...sales.daily.map((row) => row.gross))
  return <section className="ops-panel" aria-labelledby="ops-sales-title">
    <div className="ops-panel-head"><div><h2 id="ops-sales-title">Sales over time</h2><p>{dateLabel(sales.start)} – {dateLabel(sales.end)} · {sales.timezone}</p></div><span className="ops-pill">Demo sales</span></div>
    {dateRows.length ? <ul className="ops-trend">{dateRows.map(({ day, entries }) => <li key={day}>
      <span>{dateLabel(day)}</span>
      {singleCurrency && <span className="ops-bar" aria-hidden="true"><span style={{ width: (100 * entries[0].gross / max) + '%' }}/></span>}
      <strong>{entries.map((row) => money(row.gross, row.currency)).join(' · ')}</strong>
    </li>)}</ul> : <p className="ops-empty">No completed demo checkouts in this range.</p>}
  </section>
}

function RecordTable({ kind, rows, open }) {
  const orders = kind === 'orders'
  if (!rows.length) return <p className="ops-empty">{orders ? 'No orders to show.' : 'No open tickets.'}</p>
  return <div className="ops-table-scroll"><table><thead><tr>
    <th scope="col">{orders ? 'Order' : 'Ticket'}</th><th scope="col">Status</th>
    <th scope="col">{orders ? 'Order total' : 'Zoho Desk'}</th>
  </tr></thead><tbody>{rows.map((row) => <tr key={row.id}>
    <td><button className="ops-link" onClick={() => open(kind, row.id)}>{orders ? '#' + row.reference : row.subject}</button>
      {!orders && <small>{row.reference}</small>}</td><td><span className="ops-pill">{row.status}</span></td>
    <td>{orders ? money(row.gross, row.currency) : row.zoho_url
      ? <a href={row.zoho_url} target="_blank" rel="noopener noreferrer">Open in Zoho ↗</a>
      : <span>{row.sync === 'Synced' ? 'Link not configured' : row.sync}</span>}</td>
  </tr>)}</tbody></table></div>
}

function StatusPanel({ title, note, kind, rows, open }) {
  return <section className="ops-panel"><div className="ops-panel-head"><div><h2>{title}</h2><p>{note}</p></div></div>
    <RecordTable kind={kind} rows={rows} open={open}/></section>
}

function StockTable({ rows }) {
  if (!rows.length) return <p className="ops-empty">No products match this list.</p>
  return <div className="ops-table-scroll"><table><thead><tr><th scope="col">Product / SKU</th>
    <th scope="col">In stock</th><th scope="col">Ordered · 14 days</th><th scope="col">Status</th>
  </tr></thead><tbody>{rows.map((row) => <tr key={row.sku}>
    <td><strong>{row.product}</strong><small>{row.sku} · {row.category}</small></td>
    <td>{row.stock}</td><td>{row.units_ordered}</td><td><span className="ops-pill">{row.status}</span></td>
  </tr>)}</tbody></table></div>
}

function Inventory({ stock, concise = false }) {
  const demand = stock.popular.filter((row) => row.units_ordered > 0)
  return <div className="ops-inventory">
    <div className="ops-metrics">
      <div className="ops-stat"><span>Out of stock</span><strong>{stock.counts.out}</strong><small>0 units</small></div>
      <div className="ops-stat"><span>Low stock</span><strong>{stock.counts.low}</strong><small>1–{stock.threshold} units</small></div>
      <div className="ops-stat"><span>Active variants</span><strong>{stock.counts.total}</strong><small>Current catalog</small></div>
    </div>
    <section className="ops-panel"><div className="ops-panel-head"><div><h2>Restock watch</h2>
      <p>Sold-out and low-stock variants, most ordered first.</p></div></div><StockTable rows={stock.restock}/></section>
    {!concise && <section className="ops-panel"><div className="ops-panel-head"><div><h2>Most ordered</h2>
      <p>{dateLabel(stock.start)} – {dateLabel(stock.end)} · {stock.timezone}</p></div></div><StockTable rows={demand}/></section>}
    <p className="ops-muted">Demand counts non-cancelled demo orders. No stock was changed.</p>
  </div>
}

function Modal({ title, close, drawer = false, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const node = ref.current
    node.showModal()
    return () => node.close()
  }, [])
  return <dialog ref={ref} className={'ops ops-modal' + (drawer ? ' ops-drawer' : '')} aria-label={title}
    onCancel={(event) => { event.preventDefault(); close() }}>
    <header><h2>{title}</h2><button type="button" className="ops-close" onClick={close} aria-label="Close">×</button></header>
    {children}
  </dialog>
}

function Assistant({ close, openRecord, onAuthLost }) {
  const [question, setQuestion] = useState('')
  const [turn, setTurn] = useState(null)
  const [busy, setBusy] = useState(false)
  const active = useRef(null)
  useEffect(() => () => active.current?.abort(), [])
  async function ask(prompt) {
    const value = prompt.trim()
    if (!value || busy) return
    const request = new AbortController()
    active.current = request
    setBusy(true)
    setQuestion('')
    setTurn({ question: value })
    try {
      const response = await accountRequest(api + 'ask/', { method: 'POST', data: { question: value }, signal: request.signal })
      setTurn({ question: value, ...response })
    } catch (error) {
      if (request.signal.aborted) return
      if (error.status === 401 || error.status === 403) { onAuthLost(); return }
      setTurn({ question: value, error: error.message })
    } finally {
      if (!request.signal.aborted) setBusy(false)
    }
  }
  return <Modal title="Resolve AI" close={close} drawer>
    <p className="ops-drawer-intro">Ask about sales, delayed orders, open tickets, or stock. Read-only access.</p>
    <div className="ops-prompts">{prompts.map((prompt) => <button key={prompt} type="button" disabled={busy} onClick={() => ask(prompt)}>{prompt}</button>)}</div>
    <div className="ops-answer" aria-live="polite">
      {turn && <p className="ops-question">{turn.question}</p>}
      {busy && <p role="status">Checking the dashboard records…</p>}
      {turn?.error && <p className="ops-alert">{turn.error}</p>}
      {turn?.kind === 'unsupported' && <p>I can look up gross demo sales for a supported date range, delayed orders, open tickets, or low stock. I can’t calculate profit or change records.</p>}
      {turn?.kind === 'read_sales' && <><h3>{turn.data.label}</h3><p>{dateLabel(turn.data.start)} – {dateLabel(turn.data.end)} · {turn.data.timezone}</p>
        <SalesCards sales={turn.data}/><p className="ops-muted">Source: Studio Shop orders. Demo sales, not payments or profit.</p></>}
      {turn?.kind === 'read_attention' && <><h3>{turn.data.delayed_count} delayed orders · {turn.data.open_count} open tickets</h3>
        <RecordTable kind="orders" rows={turn.data.orders} open={openRecord}/><RecordTable kind="tickets" rows={turn.data.tickets} open={openRecord}/></>}
      {turn?.kind === 'read_inventory' && <Inventory stock={turn.data} concise/>}
      {turn?.kind === 'read_open_tickets' && <><h3>{turn.data.count} open tickets</h3>
        <RecordTable kind="tickets" rows={turn.data.rows} open={openRecord}/></>}
    </div>
    <form className="ops-compose" onSubmit={(event) => { event.preventDefault(); ask(question) }}>
      <label htmlFor="ops-question">Ask a question</label><div><input id="ops-question" value={question} maxLength={400} onChange={(event) => setQuestion(event.target.value)} placeholder="How did sales do this month?"/>
        <button className="ops-primary" type="submit" disabled={busy || !question.trim()}>Ask</button></div>
    </form>
  </Modal>
}

function Integrations() {
  return <><section className="ops-panel"><div className="ops-panel-head"><div><h2>Connections</h2><p>What the workspace can use today.</p></div></div>
    <div className="ops-table-scroll"><table><thead><tr><th scope="col">Connection</th><th scope="col">Availability</th></tr></thead>
      <tbody><tr><td>Studio Shop orders and tickets</td><td><span className="ops-pill">Read only</span></td></tr>
      <tr><td>Zoho Desk</td><td>Links on synced tickets when configured</td></tr>
      <tr><td>ClickUp · GitHub · Sentry</td><td><span className="ops-pill">Not set up here</span></td></tr></tbody></table></div></section>
    <section className="ops-panel"><div className="ops-panel-head"><div><h2>Payments and refunds</h2><p>Not available in this demo.</p></div></div><p className="ops-empty">No live charging, wallets, or refunds are configured. Sales figures come from demo checkout.</p></section></>
}

export default function OperationsDashboard() {
  const [theme, setTheme] = useState(() => readStaffTheme(window))
  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    saveStaffTheme(window, next)
  }
  const [session, setSession] = useState(undefined)
  const [path, setPath] = useState(route)
  const [period, setPeriod] = useState('today')
  const [data, setData] = useState(null)
  const [inventory, setInventory] = useState(null)
  const [refreshStock, setRefreshStock] = useState(0)
  const [error, setError] = useState('')
  const [assistant, setAssistant] = useState(false)
  const [record, setRecord] = useState(null)
  const pendingRecord = useRef(null)
  const resumePath = useRef(route() === '/staff/login/' ? '/staff/' : route())
  function move(next, replace = false) {
    window.history[replace ? 'replaceState' : 'pushState'](null, '', next)
    setPath(next)
  }
  function signedOut() {
    setSession(null)
    setData(null)
    setInventory(null)
    setAssistant(false)
    setRecord(null)
    move('/staff/login/', true)
  }
  useEffect(() => {
    const request = new AbortController()
    const onPop = () => setPath(route())
    window.addEventListener('popstate', onPop)
    accountRequest(api + 'session/', { signal: request.signal }).then((user) => {
      setSession(user)
      if (route() === '/staff/login/') move('/staff/', true)
    }).catch((failure) => {
      if (request.signal.aborted) return
      if (failure.status === 401 || failure.status === 403) signedOut()
      else { setError(failure.message); setSession(false) }
    })
    return () => { request.abort(); window.removeEventListener('popstate', onPop); pendingRecord.current?.abort() }
  }, [])
  useEffect(() => {
    if (!session) return
    const request = new AbortController()
    accountRequest(api + 'dashboard/?period=' + period, { signal: request.signal }).then(setData).catch((failure) => {
      if (request.signal.aborted) return
      if (failure.status === 401 || failure.status === 403) signedOut()
      else setError(failure.message)
    })
    return () => request.abort()
  }, [session, period])
  useEffect(() => {
    if (!session || path !== '/staff/products/') return
    const request = new AbortController()
    accountRequest(api + 'products/', { signal: request.signal }).then(setInventory).catch((failure) => {
      if (request.signal.aborted) return
      if (failure.status === 401 || failure.status === 403) signedOut()
      else setError(failure.message)
    })
    return () => request.abort()
  }, [session, path, refreshStock])
  async function signOut() {
    try { await accountRequest(api + 'session/', { method: 'DELETE' }); signedOut() }
    catch (failure) {
      if (failure.status === 401 || failure.status === 403) signedOut()
      else setError(failure.message)
    }
  }
  async function open(kind, id) {
    pendingRecord.current?.abort()
    const request = new AbortController()
    pendingRecord.current = request
    setAssistant(false)
    setRecord({ kind })
    try {
      const details = await accountRequest(api + kind + '/' + id + '/', { signal: request.signal })
      if (!request.signal.aborted) setRecord({ kind, details })
    } catch (failure) {
      if (!request.signal.aborted) setRecord({ kind, error: failure.message })
    }
  }
  if (session === undefined) return <main className="ops ops-login" data-ops-theme={theme}><p role="status">Checking admin access…</p></main>
  if (session === false) return <main className="ops ops-login" data-ops-theme={theme}><div className="ops-login-card"><Brand/><p role="alert">{error}</p><a href="/staff/">Try again</a></div></main>
  if (session === null) return <SignIn theme={theme} toggle={toggleTheme} onSignIn={(user) => { setSession(user); move(resumePath.current, true) }}/>
  const current = titleFor(path)
  const sales = data?.sales
  return <div className="ops ops-layout" data-ops-theme={theme}>
    <aside className="ops-sidebar"><Brand/><p className="ops-eyebrow">Workspace</p>
      <nav aria-label="Staff pages">{pages.map((page) => <a key={page.path} href={page.path}
        aria-current={current === page.name ? 'page' : undefined} onClick={(event) => {
          if (isStaffNavigation(event, event.currentTarget, window.location.href)) { event.preventDefault(); move(page.path) }
        }}><span aria-hidden="true">{page.icon}</span>{page.name}</a>)}</nav>
      <div className="ops-account"><strong>{session.name}</strong><small>Administrator</small><button type="button" onClick={signOut}>Sign out</button><a href="/">Back to storefront ↗</a></div>
    </aside>
    <main className="ops-workspace">
      <header className="ops-topbar"><div><p className="ops-eyebrow">Store operations</p><h1>{current}</h1>
        <p>{current === 'Overview' ? 'Sales, orders, and support at a glance.' : 'Studio Shop staff workspace'}</p></div>
        <div className="ops-top-actions"><ThemeSwitch theme={theme} toggle={toggleTheme}/>
        <button className="ops-primary" type="button" onClick={() => setAssistant(true)}><span aria-hidden="true">✦</span> Ask Resolve AI</button></div></header>
      {error && <p className="ops-alert" role="alert">{error}</p>}
      {current === 'Overview' && <div className="ops-period"><label htmlFor="ops-period">Sales period</label><select id="ops-period" value={period} onChange={(event) => { setError(''); setData(null); setPeriod(event.target.value) }}>
            {Object.entries(periods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select><span>{sales?.timezone || "Store calendar"}</span></div>}
      {current === 'Products' ? <>
        <div className="ops-period"><strong>Inventory at a glance</strong><button className="ops-link" type="button"
          onClick={() => { setInventory(null); setError(''); setRefreshStock((value) => value + 1) }}>Refresh stock</button></div>
        {inventory ? <Inventory stock={inventory}/> : !error && <p className="ops-empty" role="status">Loading stock…</p>}
      </> : current === 'Integrations' ? <Integrations/> : !data ? !error && <p className="ops-empty" role="status">Loading store data…</p> : <>
        {current === 'Overview' && <>
          <SalesCards sales={sales}/><SalesTrend sales={sales}/>
          <div className="ops-columns"><StatusPanel kind="orders" title="Needs attention" note={data.attention.delayed_count + ' delayed orders right now'} rows={data.attention.orders} open={open}/>
            <StatusPanel kind="tickets" title="Support inbox" note={data.attention.open_count + ' open or in progress'} rows={data.attention.tickets} open={open}/></div>
        </>}
        {current === 'Orders' && <StatusPanel kind="orders" title="Recent orders" note="Latest 20 demo orders" rows={data.recent_orders} open={open}/>}
        {current === 'Support' && <StatusPanel kind="tickets" title="Open tickets" note={data.attention.open_count + ' open or in progress'} rows={data.attention.tickets} open={open}/>}
      </>}
      <footer className="ops-footer">Demo commerce · No payment collection or real fulfillment.</footer>
    </main>
    {assistant && <Assistant close={() => setAssistant(false)} openRecord={open} onAuthLost={signedOut}/>}
    {record && <Modal title={record.kind === 'orders' ? 'Order details' : 'Ticket details'} close={() => { pendingRecord.current?.abort(); setRecord(null) }}>
      {record.error ? <p className="ops-alert">{record.error}</p> : !record.details ? <p role="status">Loading record…</p>
        : <div className="ops-record"><strong>{record.details.reference} · {record.details.status}</strong>
          {record.kind === 'orders'
            ? <dl><dt>Item sales</dt><dd>{money(record.details.items, record.details.currency)}</dd><dt>Shipping</dt><dd>{money(record.details.shipping, record.details.currency)}</dd><dt>Gross total</dt><dd>{money(record.details.gross, record.details.currency)}</dd><dt>Estimated delivery</dt><dd>{date(record.details.expected_at)}</dd></dl>
            : <><h3>{record.details.subject}</h3><p>{record.details.summary}</p>
              {record.details.zoho_url ? <a href={record.details.zoho_url} target="_blank" rel="noopener noreferrer">Open in Zoho ↗</a> : <p>{record.details.sync}</p>}</>}
        </div>}
    </Modal>}
  </div>
}
