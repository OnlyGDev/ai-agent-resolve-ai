import { useEffect, useRef, useState } from 'react'
import { accountRequest } from './accountApi.js'
import { apiAssetUrl } from './apiEndpoints.js'
import { fetchCatalogList } from './catalogApi.js'
import { readPendingOrder, removePurchased, setBagQuantity, useBag, writePendingOrder } from './cartStore.js'
import './commerce.css'
import AccountShell from './AccountShell.jsx'
import { usePageSupportOrder, useSupportLauncher } from './supportLauncherContext.js'

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const amount = (minor) => usd.format(minor / 100)
const ordersUrl = '/api/demo-orders/'
const loginForCheckout = '/login?next=%2Fcheckout'

function useCatalog(items, attempt = 0) {
  const slugs = items.map((item) => item.slug).sort().join(',')
  const [state, setState] = useState(null)
  useEffect(() => {
    if (!slugs) return
    const controller = new AbortController()
    const params = new URLSearchParams()
    for (const slug of slugs.split(',')) params.append('slug', slug)
    fetchCatalogList('/api/products/?' + params, controller.signal).then((results) => {
      if (!controller.signal.aborted) setState({ slugs, attempt, products: new Map(results.map((item) => [item.slug, item])) })
    }).catch((failure) => {
      if (!controller.signal.aborted) setState({ slugs, attempt, error: failure.message })
    })
    return () => controller.abort()
  }, [slugs, attempt])
  return state?.slugs === slugs && state.attempt === attempt ? state : null
}

function shopTotals(items, products) {
  const ready = items.length > 0 && items.every((item) => {
    const product = products?.get(item.slug)
    return product?.available && product.currency === 'USD'
  })
  const total = items.reduce((sum, line) => sum + (products?.get(line.slug)?.price_minor ?? 0) * line.quantity, 0)
  return { ready, total }
}

function ItemsTable({ items, products, editable }) {
  return <ul className="commerce-lines" aria-label="Bag items">
    {items.map((line) => {
      const product = products.get(line.slug)
      const name = product?.name ?? line.slug
      return <li key={line.slug}>
        {product && <img src={apiAssetUrl(product.image_url)} width="86" height="62" alt=""/>}
        <div className="commerce-line-name"><strong>{name}</strong><span>{product?.available ? amount(product.price_minor) + ' each' : 'Unavailable'}</span></div>
        <div className="commerce-line-quantity">
          {editable ? <><label>Qty <select aria-label={'Quantity for ' + name} value={line.quantity} onChange={(event) => setBagQuantity(line.slug, Number(event.target.value))}>
            {Array.from({length:20}, (_,index) => <option key={index+1} value={index+1}>{index+1}</option>)}
          </select></label><button type="button" className="commerce-link" aria-label={'Remove ' + name} onClick={() => setBagQuantity(line.slug, 0)}>Remove</button></> : <span>Qty {line.quantity}</span>}
        </div>
        <strong>{product?.available ? amount(product.price_minor * line.quantity) : '—'}</strong>
      </li>
    })}
  </ul>
}

function Totals({ total, shipping = 0 }) {
  return <dl className="commerce-totals">
    <div><dt>Subtotal</dt><dd>{amount(total - shipping)}</dd></div><div><dt>Demo shipping</dt><dd>{shipping ? amount(shipping) : 'Free'}</dd></div><div><dt>Total</dt><dd>{amount(total)}</dd></div>
  </dl>
}

function CartPage() {
  const items = useBag()
  const [attempt, setAttempt] = useState(0)
  const state = useCatalog(items, attempt)
  const { ready, total } = shopTotals(items, state?.products)
  return <>
    <h1>Your bag</h1>
    {!items.length ? <><p>Your bag is empty.</p><a className="account-submit" href="/#products">Browse products</a></>
      : state?.error ? <><p className="account-error" role="alert">Couldn’t load current prices.</p><button className="account-secondary" type="button" onClick={() => setAttempt(attempt+1)}>Try again</button></>
      : !state ? <p role="status">Loading your bag…</p>
      : <>
        <ItemsTable items={items} products={state.products} editable />
        {ready ? <><Totals total={total}/><a className="account-submit commerce-primary" href="/checkout">Demo checkout</a></>
          : <p role="status">Remove unavailable items before checking out.</p>}
      </>}
  </>
}

function addressText(a) {
  return [a.recipient,a.line1,a.line2,a.city,a.region,a.postal_code,a.country_code].filter(Boolean).join(', ')
}

function CheckoutPage() {
  const items = useBag()
  const [attempt, setAttempt] = useState(0)
  const [addresses, setAddresses] = useState(null)
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const [pending, setPending] = useState(readPendingOrder)
  const [error, setError] = useState('')
  const catalog = useCatalog(items, attempt)
  const { ready, total } = shopTotals(items, catalog?.products)

  useEffect(() => {
    const controller = new AbortController()
    accountRequest('/api/account/addresses/', { signal: controller.signal }).then((payload) => {
      if (!controller.signal.aborted) {
        setAddresses(payload.addresses)
        setSelected((current) => payload.addresses.find((address) => address.id === current)?.id ?? payload.addresses[0]?.id ?? '')
      }
    }).catch((failure) => {
      if (controller.signal.aborted) return
      if (failure.status === 401) window.location.replace(loginForCheckout)
      else setError(failure.message)
    })
    return () => controller.abort()
  }, [attempt])

  async function submit(order) {
    if (lock.current) return
    lock.current = true
    setBusy(true)
    setError('')
    writePendingOrder(order)
    setPending(order)
    try {
      const { order: placed } = await accountRequest(ordersUrl, {
        method: 'POST', data: order.payload, extraHeaders: { 'Idempotency-Key': order.key },
      })
      removePurchased(order.payload.items)
      writePendingOrder(null)
      window.location.replace('/orders/' + placed.id + '/confirmation')
    } catch (failure) {
      if (failure.status === 401) {
        window.location.replace(loginForCheckout)
      } else if ([400, 403, 404, 409].includes(failure.status)) {
        writePendingOrder(null)
        setPending(null)
        setError(failure.message)
        setAttempt((current) => current + 1)
      } else {
        setError('I couldn’t confirm whether the demo order went through. Retry here to check the same submission.')
      }
    } finally {
      setBusy(false)
      lock.current = false
    }
  }

  return <>
    <h1>Demo checkout</h1>
    <p className="commerce-demo"><strong>No payment will be taken.</strong> This is a simulation. Nothing will be shipped.</p>
    {error && <p className="account-error" role="alert">{error}</p>}
    {pending ? <section className="commerce-pending"><h2>Check your last submission</h2><p>Retrying uses the same checkout key and won’t place a duplicate order.</p><button className="account-submit" type="button" disabled={busy} onClick={() => submit(pending)}>{busy ? 'Checking…' : 'Check submitted order'}</button></section>
      : !items.length ? <><p>Your bag is empty.</p><a href="/#products">Browse products</a></>
      : <>
        {catalog?.error && <p className="account-error" role="alert">Couldn’t load current prices.</p>}
        {!addresses || !catalog?.products ? <>{error || catalog?.error ? <button className="account-secondary" type="button" onClick={() => { setError(''); setAttempt(attempt+1) }}>Try again</button> : <p role="status">Loading checkout…</p>}</>
          : catalog.products && <>
            <ItemsTable items={items} products={catalog.products} editable={false}/>
            {ready ? <Totals total={total}/> : <p role="status">Some items are unavailable. <a href="/cart">Review your bag</a>.</p>}
            <form className="account-form" onSubmit={(event) => {
              event.preventDefault()
              if (ready && selected) submit({ key: crypto.randomUUID(), payload: {
                address_id: selected, items, expected_total_minor: total,
              }})
            }}>
              <h2>Saved shipping address</h2>
              {!addresses.length ? <p><a href="/account/addresses?next=%2Fcheckout">Add a saved address</a> to continue.</p>
                : <>
                  <fieldset className="commerce-addresses"><legend className="sf-hidden">Choose a shipping address</legend>
                    {addresses.map((address) => <label key={address.id}><input type="radio" name="address" value={address.id} checked={selected===address.id} onChange={() => setSelected(address.id)}/>
                      <span><strong>{address.label || address.recipient}{address.is_default ? ' · Default' : ''}</strong><span>{addressText(address)}</span></span></label>)}
                  </fieldset><a href="/account/addresses?next=%2Fcheckout">Manage saved addresses</a>
                </>}
              <div className="account-actions"><button className="account-submit" type="submit" disabled={!ready || !selected || busy}>Place demo order</button><a href="/cart">Back to bag</a></div>
            </form>
          </>}
      </>}
  </>
}

function ConfirmationPage({id}) {
  const openSupport = useSupportLauncher()
  const [order, setOrder] = useState(null)
  usePageSupportOrder(order?.id)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    accountRequest(ordersUrl + id + '/', { signal: controller.signal }).then((payload) => {
      if (!controller.signal.aborted) setOrder(payload.order)
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message)
    })
    return () => controller.abort()
  }, [id, attempt])
  return <>
    <h1>{order ? 'Demo order placed' : 'Order confirmation'}</h1>
    {error ? <><p className="account-error" role="alert">{error}</p><button className="account-secondary" type="button" onClick={() => { setError(''); setAttempt(attempt+1) }}>Try again</button><p><a href="/login">Sign in</a></p></>
      : !order ? <p role="status">Loading confirmation…</p>
      : <>
        <p>No payment was taken and nothing will be shipped.</p>
        <p className="commerce-reference"><strong>Order reference:</strong> {order.id}</p>
        <p><strong>Demo shipping address:</strong> {addressText(order.address)}</p>
        <ul className="commerce-lines" aria-label="Ordered items">{order.items.map((item,index) => <li key={index}><img src={apiAssetUrl(item.image_url)} width="86" height="62" alt=""/><strong>{item.name}</strong><span>Qty {item.quantity}</span><strong>{amount(item.unit_price_minor * item.quantity)}</strong></li>)}</ul>
        <Totals total={order.total_minor} shipping={order.shipping_minor}/>
        <div className="account-actions tracking-footer"><a href="/" className="account-submit commerce-primary">Continue shopping</a><a href="/account/orders">My orders</a><a href={'/account/orders/' + order.id + '/tracking'}>Track order</a><button type="button" className="account-secondary" aria-haspopup="dialog" onClick={() => openSupport({ id: order.id })}>Get help with this order</button></div>
      </>}
  </>
}

export default function CommercePage({path, orderId}) {
  if (orderId) return <AccountShell active="orders" loginPath={path} cardClass="commerce-card"><ConfirmationPage id={orderId}/></AccountShell>
  return <div className="account-page">
    <div className="sf-banner">DEMONSTRATION STORE <span>·</span> No real purchases or shipments</div>
    <header className="account-header"><a className="account-brand" href="/"><span aria-hidden="true">✳</span> Studio Shop</a><a href="/account/profile">Account</a></header>
    <main className="account-card commerce-card"><p className="account-kicker">STUDIO SHOP / {path === '/cart' ? 'BAG' : 'CHECKOUT'}</p>
      {path === '/cart' ? <CartPage/> : <CheckoutPage/>}
    </main>
  </div>
}
