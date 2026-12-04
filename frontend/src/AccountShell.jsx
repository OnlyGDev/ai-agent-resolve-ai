import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi.js'
import './account.css'

const links = [
  ['profile', 'My profile', '/account/profile', 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 8a8 8 0 0 1 16 0'],
  ['orders', 'My orders', '/account/orders', 'M4 7h16v13H4zM7 7V4h10v3m-8 5h6'],
  ['addresses', 'Saved addresses', '/account/addresses', 'M19 10c0 5-7 10-7 10S5 15 5 10a7 7 0 0 1 14 0Zm-7 2a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z'],
  ['settings', 'Settings', '/account/settings', 'M4 7h16M4 17h16M9 4v6m6 4v6'],
]

function Glyph({ path }) {
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path}/></svg>
}

export function AccountFrame({ children }) {
  return <div className="account-page">
    <div className="sf-banner">DEMONSTRATION STORE <span>·</span> No real purchases or shipments</div>
    <header className="account-header"><a className="account-brand" href="/"><span aria-hidden="true">✳</span> Studio Shop</a><a href="/">Back to shop</a></header>
    {children}
  </div>
}

export function AccountSettings() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function signOut() {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await accountRequest('/api/auth/logout/', { method: 'POST' })
      window.location.replace('/login')
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
    }
  }
  return <>
    <h1>Settings</h1><p>Manage your Studio Shop session on this device.</p>
    <section className="account-setting">
      <h2>Sign-in session</h2><p>Signing out does not remove your saved addresses or orders.</p>
      {error && <p role="alert" className="account-error">{error}</p>}
      <button className="account-secondary" type="button" onClick={signOut} disabled={busy}>{busy ? 'Signing out…' : 'Sign out'}</button>
    </section>
  </>
}

export default function AccountShell({ active, loginPath, cardClass = '', children }) {
  const [user, setUser] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    accountRequest('/api/auth/me/', { signal: controller.signal }).then(({user: current}) => {
      if (controller.signal.aborted) return
      if (current) setUser(current)
      else window.location.replace('/login?next=' + encodeURIComponent(loginPath))
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message)
    })
    return () => controller.abort()
  }, [attempt, loginPath])

  return <AccountFrame>{user ? <div className="account-workspace">
    <aside className="account-sidebar">
      <div className="account-identity">
        <div className="account-avatar"><Glyph path={links[0][3]}/></div>
        <div><p className="account-kicker">MY ACCOUNT</p><strong>{[user.first_name, user.last_name].filter(Boolean).join(' ') || 'Studio Shop customer'}</strong></div>
      </div>
      <nav className="account-sidebar-nav" aria-label="Customer account">
        {links.map(([id, label, href, icon]) => <a key={id} href={href} aria-current={active === id ? 'page' : undefined}><Glyph path={icon}/><span>{label}</span></a>)}
      </nav>
    </aside>
    <main className={'account-card account-section ' + cardClass}>
      <p className="account-kicker">STUDIO SHOP / ACCOUNT</p>
      {typeof children === 'function' ? children(setUser) : children}
    </main>
  </div> : <main className="account-card">
    <h1>My account</h1>
    {error ? <><p className="account-error" role="alert">{error}</p><button className="account-secondary" type="button" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button></> : <p role="status">Loading your account…</p>}
  </main>}</AccountFrame>
}
