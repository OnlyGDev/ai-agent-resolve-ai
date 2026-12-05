import { useEffect, useState } from 'react'
import './App.css'
import { apiUrl } from './apiEndpoints.js'

export default function App() {
  const [api, setApi] = useState('checking')

  useEffect(() => {
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 8000)
    fetch(apiUrl('/api/health/'), { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('API unavailable')
        const data = await response.json()
        setApi(data.status === 'ok' ? 'connected' : 'offline')
      })
      .catch(() => {
        if (!controller.signal.aborted) setApi('offline')
      })
      .finally(() => clearTimeout(timeout))
    const handleTimeout = () => setApi('offline')
    controller.signal.addEventListener('abort', handleTimeout)
    return () => {
      controller.signal.removeEventListener('abort', handleTimeout)
      clearTimeout(timeout)
      controller.abort()
    }
  }, [])

  return (
    <main className="shell">
      <header>
        <a className="brand" href="/" aria-label="Resolve AI home"><span className="brand-mark">r.</span> resolve<span className="brand-ai">ai</span></a>
        <span className="environment">Development workspace</span>
      </header>
      <section className="intro">
        <p className="eyebrow">NOVA STORE / CUSTOMER EXPERIENCE</p>
        <h1>Better support.<br /><span>From the first message.</span></h1>
        <p className="description">A workspace for investigating customer questions, finding the right answers and keeping your team in control.</p>
        <div className={`connection ${api}`} role="status"><span className="status-dot" />{api === 'checking' ? 'Checking backend connection…' : api === 'connected' ? 'Django API connected' : 'Backend offline — start the Django server'}</div>
      </section>
      <section className="modules" aria-label="Planned platform modules">
        <article><span className="module-number">01 / CUSTOMER</span><h2>Nova storefront</h2><p>Products, orders and a direct line to support. A familiar place for every customer.</p><span className="planned">Planned</span></article>
        <article><span className="module-number">02 / TEAM</span><h2>Support workspace</h2><p>Conversations, investigations and approvals. Everything your team needs to resolve an issue.</p><span className="planned">Planned</span></article>
        <article><span className="module-number">03 / INTELLIGENCE</span><h2>Agent engine</h2><p>Verified order data and policy evidence, with human review for sensitive actions.</p><span className="planned">Planned</span></article>
      </section>
      <footer><span>Resolve AI · Ecommerce support platform</span><a href="/api/health/" target="_blank" rel="noreferrer">API health ↗</a></footer>
    </main>
  )
}
