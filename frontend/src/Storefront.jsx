import { useEffect, useRef, useState } from 'react'
import { addToBag, useBag } from './cartStore.js'
import './storefront.css'
import { apiAssetUrl, apiUrl } from "./apiEndpoints.js"
import { accountRequest } from "./accountApi.js"
import { supportAccess } from "./supportAccess.js"
import { fetchCatalogList } from './catalogApi.js'
import { useSupportLauncher } from './supportLauncherContext.js'

const policies = [
  ['Shipping', 'Delivery estimates shown in this demo are examples. Nothing is shipped.'],
  ['Returns', 'Explore the returns flow in a later milestone. No returns or refunds are processed here.'],
]
const price = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 })

const studioProductPhotos = { lamp: 'lamp', mug: 'mug', mat: 'mat', tray: 'tray' }
const studioPhoto = (name) => import.meta.env.BASE_URL + 'studio-photos/' + name + '.jpg'

function ProductArt({ item, preview = false }) {
  const photo = Object.hasOwn(studioProductPhotos, item.slug) ? studioProductPhotos[item.slug] : null
  return <span className="sf-product-media"><img className={photo ? 'sf-photo-' + photo : undefined}
    src={photo ? studioPhoto(photo) : apiAssetUrl(item.image_url)} alt="" width="360" height="270"
    loading={preview ? 'eager' : 'lazy'} decoding="async"/></span>
}

export default function Storefront() {
  const { browseOnly, signInHref } = supportAccess(window.location.origin)
  const [signedIn, setSignedIn] = useState(false)
  useEffect(() => {
    if (browseOnly) return
    let pending
    function checkSession() {
      pending?.abort()
      const controller = new AbortController()
      pending = controller
      accountRequest('/api/auth/me/', { signal: controller.signal }).then(({ user }) => {
        if (!controller.signal.aborted) setSignedIn(Boolean(user))
      }).catch(() => {
        if (!controller.signal.aborted) setSignedIn(false)
      })
    }
    const restore = (event) => { if (event.persisted) checkSession() }
    checkSession()
    window.addEventListener('pageshow', restore)
    return () => { window.removeEventListener('pageshow', restore); pending?.abort() }
  }, [browseOnly])
  const [products, setProducts] = useState([])
  const [categories, setCategories] = useState([])
  const [catalogState, setCatalogState] = useState('loading')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timeout = setTimeout(() => { controller.abort(); setCatalogState('error') }, 8000)
    Promise.all([
      fetchCatalogList('/api/products/?featured=true', controller.signal),
      fetchCatalogList('/api/categories/', controller.signal),
    ]).then(([productRows, categoryRows]) => {
      if (controller.signal.aborted) return
      setProducts(productRows)
      setCategories(categoryRows)
      setCatalogState('ready')
    }).catch(() => {
      if (!controller.signal.aborted) setCatalogState('error')
    }).finally(() => clearTimeout(timeout))
    return () => { clearTimeout(timeout); controller.abort() }
  }, [attempt])
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [menu, setMenu] = useState(false)
  const dialog = useRef(null)
  const openSupport = useSupportLauncher()
  const catalog = useRef(null)
  const [preview, setPreview] = useState(null)
  const [bagNotice, setBagNotice] = useState('')
  const [previewNotice, setPreviewNotice] = useState('')
  const bagCount = useBag().reduce((total, item) => total + item.quantity, 0)
  const filtered = products.filter((item) => (!category || category === item.category.slug) && (item.name + ' ' + item.category.name).toLowerCase().includes(query.toLowerCase()))
  const categoryName = categories.find((item) => item.slug === category)?.name
  const scrollToCatalog = () => catalog.current?.scrollIntoView({ block: 'start' })
  function chooseCategory(value) {
    setCategory(value); setDraft(''); setQuery(''); setMenu(false); scrollToCatalog()
  }
  function openPreview(title, detail, item = null) {
    setPreviewNotice(''); setPreview({ title, detail, item }); dialog.current?.showModal()
  }
  function openHelp() { openSupport() }

  return <div className="store">
    <a className="sf-skip" href="#store-main">Skip to content</a>
    <div className="sf-banner">DEMONSTRATION STORE <span>·</span> No real purchases or shipments</div>
    <header className="sf-header">
      <div className="sf-wrap sf-nav">
        <a href="#" className="sf-brand" aria-label="Studio Shop home"><span aria-hidden="true">✳</span> Studio<span> Shop</span></a>
        <button className="sf-menu" type="button" aria-expanded={menu} aria-controls="store-nav" onClick={() => setMenu(!menu)}>{menu ? 'Close menu' : 'Menu'}</button>
        <nav id="store-nav" className={menu ? 'sf-links open' : 'sf-links'} aria-label="Store navigation">
          <button type="button" onClick={() => chooseCategory('')}>Shop</button><a href="#categories" onClick={() => setMenu(false)}>Categories</a><a href="#help" onClick={() => setMenu(false)}>Help</a>
        </nav>
        <form className="sf-search" role="search" onSubmit={(event) => { event.preventDefault(); setQuery(draft.trim()); setCategory(''); scrollToCatalog() }}>
          <label className="sf-hidden" htmlFor="store-search">Search demo products</label><input id="store-search" type="search" placeholder="Find studio essentials…" value={draft} onChange={(event) => setDraft(event.target.value)}/><button type="submit" aria-label="Search">↗</button>
        </form>
        <a className="sf-account" href={signedIn ? '/account/profile' : signInHref}>{signedIn ? 'My account' : 'Sign in'}</a>
        <a className="sf-bag" href="/cart">Bag <span>{bagCount}</span></a>
      </div>
    </header>
    <main id="store-main" className="sf-wrap">
      <section className="sf-hero">
        <div className="sf-hero-copy"><p className="sf-kicker">THE STUDIO EDIT</p><h1>Make your studio a better place.</h1><p>Home-studio inspiration and desk essentials for the space where you record, edit, and create.</p><a className="sf-primary" href="#products">Shop studio essentials <span aria-hidden="true">↗</span></a></div>
        <div className="sf-hero-visual"><img src={studioPhoto('hero')} alt="A sunlit studio desk with a boom microphone, monitor, and plants" width="1300" height="867" fetchPriority="high"/><span>01 / THE CREATOR DESK</span></div>
      </section>
      <section className="sf-section sf-studio-notes" aria-labelledby="studio-notes-title">
        <p className="sf-kicker">SETUP INSPIRATION</p>
        <h2 id="studio-notes-title">Set up your space</h2>
        <div className="sf-studio-grid">
          <article><img src={studioPhoto('lighting')} alt="A phone being adjusted on a ring-light stand" width="860" height="1288" loading="lazy" decoding="async"/><div><h3>Light the scene</h3><p>A light on a stand gives you room to frame the shot without taking up desk space.</p></div></article>
          <article><img src={studioPhoto('audio')} alt="A boom microphone and a small orange lamp in a sunlit studio" width="900" height="675" loading="lazy" decoding="async"/><div><h3>Set up for sound</h3><p>A boom arm keeps your mic close and leaves the desk clear for editing.</p></div></article>
        </div>
        <p className="sf-studio-note">Setup photos are for inspiration. Shop the demo products below.</p>
      </section>
      <section id="categories" className="sf-section" aria-labelledby="category-title">
        <p className="sf-kicker">FIND YOUR THING</p><h2 id="category-title">Shop by category</h2>
        <div className="sf-categories">{categories.map(({ slug, name, description }, index) => <button type="button" key={slug} onClick={() => chooseCategory(slug)}><span className="sf-number">0{index + 1}</span><span><strong>{name}</strong><small>{description}</small></span><span aria-hidden="true">↗</span></button>)}</div>
      </section>
      <section id="products" className="sf-section" ref={catalog} aria-labelledby="product-title">
        <div className="sf-cart-status" role="status">{bagNotice}</div>
        <div className="sf-heading"><div><p className="sf-kicker">STUDIO SHOP COLLECTION</p><h2 id="product-title">{categoryName || (query ? 'Search results' : 'Studio essentials')}</h2></div>{(query || category) && <button type="button" className="sf-text-button" onClick={() => chooseCategory('')}>Clear filters</button>}</div>
        {catalogState === 'loading' && <p className="sf-count" role="status">Loading products…</p>}
        {catalogState === 'error' && <div className="sf-empty"><p role="alert">The catalog couldn’t load.</p><button className="sf-text-button" type="button" onClick={() => { setCatalogState('loading'); setAttempt(attempt + 1) }}>Try again</button></div>}
        {catalogState === 'ready' && <><p className="sf-count" role="status">{filtered.length} {filtered.length === 1 ? 'product' : 'products'}{query ? ' for “' + query + '”' : ''}</p>
        {filtered.length === 0 ? <p className="sf-empty">{query || category ? 'No matching products. Try “lamp”, “mug”, or clear your search.' : 'No featured products are available right now.'}</p> : <div className="sf-products">{filtered.map((item) => <article key={item.slug}><button type="button" className="sf-product" onClick={() => openPreview(item.name, item.available ? 'Sample product · In stock in the demo' : 'Sample product · Out of stock in the demo', item)}><ProductArt item={item}/><span className="sf-product-info"><span><small>{item.category.name}</small><strong>{item.name}</strong></span><span>{price.format(item.price_minor / 100)}</span></span></button><button className="sf-product-action" type="button" aria-label={'Add ' + item.name + ' to bag'} disabled={!item.available} onClick={() => setBagNotice(item.name + ': ' + addToBag(item.slug))}>{item.available ? 'Add to bag' : 'Out of stock'}</button></article>)}</div>}</>}
      </section>
      <section className="sf-policies" aria-label="Store information">{policies.map(([title, detail]) => <button type="button" key={title} onClick={() => openPreview(title, detail)}>{title} <span aria-hidden="true">↗</span></button>)}<button type="button" aria-haspopup="dialog" onClick={openHelp}>Order help <span aria-hidden="true">↗</span></button></section>
      <section id="help" className="sf-help" aria-labelledby="help-title"><div><p className="sf-kicker">HERE TO HELP</p><h2 id="help-title">Need a hand with an order?</h2><p>See how shoppers will find delivery answers, ask about returns, or reach support.</p></div><button type="button" className="sf-primary" aria-haspopup="dialog" onClick={openHelp}>Explore support <span aria-hidden="true">↗</span></button></section>
    </main>
    <footer className="sf-wrap sf-footer"><span><strong>Studio Shop</strong> · A Resolve AI prototype</span><a href="#products">Shop</a><a href="#help">Help</a><a href={apiUrl('/api/support/help/')}>Help Center</a><button className="sf-text-button" type="button" onClick={() => openPreview('Studio Shop', 'All products and prices are sample data. Demo orders are simulated. No payments or shipments are made.')}>About this demo</button></footer>
    <dialog className="sf-dialog" ref={dialog} aria-labelledby="preview-title">
      <form method="dialog"><button type="submit" className="sf-close" aria-label="Close preview">×</button></form>
      {preview && <><p className="sf-kicker">DEMO PREVIEW</p><h2 id="preview-title">{preview.title}</h2>{preview.item && <ProductArt item={preview.item} preview/>}<p>{preview.detail}</p>{preview.item && <><small className="sf-photo-note">Photo for illustration</small><strong>{price.format(preview.item.price_minor / 100)}</strong><button className="sf-product-action" type="button" disabled={!preview.item.available} onClick={() => setPreviewNotice(addToBag(preview.item.slug))}>Add to bag</button>{previewNotice && <p role="status">{previewNotice} <a href="/cart">View bag</a></p>}</>}</>}
    </dialog>
  </div>
}
