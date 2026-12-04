import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi.js'
import './tracking.css'
import { usePageSupportOrder, useSupportLauncher } from './supportLauncherContext.js'

const ordersUrl = '/api/orders/'
const orderFilters = [
  ['all', 'All orders'], ['processing', 'Processing'], ['in_transit', 'In transit'], ['delivered', 'Delivered'], ['cancelled', 'Cancelled'],
]
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const showDate = (value) => date.format(new Date(value))
const receiptPath = (id) => '/orders/' + id + '/confirmation'
const trackingPath = (id) => '/account/orders/' + id + '/tracking'

function TrackingBadge({ tracking }) {
  return <span className={tracking.is_delayed ? 'tracking-badge tracking-delay' : 'tracking-badge'}>{tracking.label}</span>
}

function useOrdersResource(url, backPath, attempt) {
  const [state, setState] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    accountRequest(url, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setState({ url, attempt, data })
    }).catch((failure) => {
      if (controller.signal.aborted) return
      if (failure.status === 401) window.location.replace('/login?next=' + encodeURIComponent(backPath))
      else setState({ url, attempt, error: failure.message })
    })
    return () => controller.abort()
  }, [url, backPath, attempt])
  return state?.url === url && state.attempt === attempt ? state : null
}

function OrderHistory() {
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState('all')
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState(false)
  const [seedError, setSeedError] = useState('')
  const state = useOrdersResource(ordersUrl + '?page=' + page + '&status=' + filter, '/account/orders', attempt)

  async function addExample() {
    if (busy) return
    setBusy(true)
    setSeedError('')
    try {
      const result = await accountRequest(ordersUrl + 'demo-delayed/', { method: 'POST', data: {} })
      window.location.assign(trackingPath(result.order_id))
    } catch (failure) {
      if (failure.status === 401) window.location.replace('/login?next=%2Faccount%2Forders')
      else setSeedError(failure.message)
      setBusy(false)
    }
  }
  return <>
    <h1>My orders</h1>
    <p>Review your Studio Shop demo orders and follow their simulated delivery progress.</p>
    <div className="tracking-filters" role="group" aria-label="Filter orders by status">
      {orderFilters.map(([id, label]) => <button key={id} type="button" aria-pressed={filter === id} onClick={() => { if (filter !== id) { setFilter(id); setPage(1) } }}>{label}</button>)}
    </div>
    {!state ? <p role="status">Loading your orders…</p>
      : state.error ? <><p role="alert" className="account-error">{state.error}</p><button className="account-secondary" type="button" onClick={() => setAttempt(attempt+1)}>Try again</button></>
      : <>
        {state.data.orders.length ? <ul className="tracking-orders" aria-label="Your orders">
          {state.data.orders.map((order) => <li key={order.id}>
            <div className="tracking-head"><h2>Order {order.id.slice(0,8).toUpperCase()}</h2><TrackingBadge tracking={order.tracking}/></div>
            <p><time dateTime={order.created_at}>{showDate(order.created_at)}</time> · {order.item_count} {order.item_count === 1 ? 'item' : 'items'} · {usd.format(order.total_minor / 100)}</p>
            <div className="account-actions"><a href={receiptPath(order.id)}>View order</a><a href={trackingPath(order.id)}>Track order</a></div>
          </li>)}
        </ul> : filter === 'all' ? <p>You haven’t placed any demo orders yet. <a href="/#products">Browse products</a>.</p> : <p role="status">No orders in this status.</p>}
        {state.data.pages > 1 && <nav aria-label="Order history pages" className="account-actions tracking-pages">
          <button type="button" className="account-secondary" disabled={state.data.page <= 1} onClick={() => setPage(state.data.page - 1)}>Previous</button>
          <span>Page {state.data.page} of {state.data.pages}</span>
          <button type="button" className="account-secondary" disabled={state.data.page >= state.data.pages} onClick={() => setPage(state.data.page + 1)}>Next</button>
        </nav>}
        {state.data.demo_scenario_available && <section className="tracking-demo">
          <h2>Try a delayed delivery</h2><p>Add one simulated order to your account using your saved test address. This does not change stock or schedule a shipment.</p>
          {seedError && <p role="alert" className="account-error">{seedError} <a href="/account/addresses">Saved addresses</a></p>}
          <button type="button" className="account-secondary tracking-seed" disabled={busy} onClick={addExample}>{busy ? 'Opening example…' : 'Open delayed demo order'}</button>
        </section>}
      </>}
  </>
}

function TrackingPage({id}) {
  const openSupport = useSupportLauncher()
  const [attempt, setAttempt] = useState(0)
  const state = useOrdersResource(ordersUrl + id + '/tracking/', trackingPath(id), attempt)
  const summary = state?.data?.tracking
  usePageSupportOrder(summary ? id : null, summary)
  return <>
    <h1>Track your order</h1>
    <p>Demo timeline. No package is actually being shipped.</p>
    {!state ? <p role="status">Loading tracking…</p>
      : state.error ? <><p role="alert" className="account-error">{state.error}</p><button className="account-secondary" type="button" onClick={() => setAttempt(attempt+1)}>Try again</button></>
      : <>
        <div className="tracking-head"><h2>Order {id.slice(0,8).toUpperCase()}</h2><TrackingBadge tracking={summary}/></div>
        {summary.expected_at && <p><strong>{summary.is_delayed ? 'Original estimate:' : 'Demo delivery estimate:'}</strong> <time dateTime={summary.expected_at}>{showDate(summary.expected_at)}</time></p>}
        {summary.is_delayed && <p className="tracking-warning">The demo delivery estimate passed without a delivery update.</p>}
        {state.data.events.length ? <ol className="tracking-events" aria-label="Tracking timeline">
          {state.data.events.map((event,index) => <li key={event.kind + event.occurred_at + index}><strong>{event.label}</strong><time dateTime={event.occurred_at}>{showDate(event.occurred_at)}</time></li>)}
        </ol> : <p>No tracking events are available for this order.</p>}
        <div className="account-actions tracking-footer"><a href="/account/orders">Back to my orders</a><a href={receiptPath(id)}>View order</a><button type="button" className="account-secondary" aria-haspopup="dialog" onClick={() => openSupport({ id, tracking: summary })}>Get help with this order</button></div>
      </>}
  </>
}

export default function CustomerOrders({trackingId}) {
  return trackingId ? <TrackingPage id={trackingId}/> : <OrderHistory/>
}
