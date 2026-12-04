import { useEffect, useState } from 'react'
import AddressBook from './AddressBook.jsx'
import CustomerOrders from './OrderHistory.jsx'
import { accountRequest } from './accountApi.js'
import AccountShell, { AccountFrame, AccountSettings } from './AccountShell.jsx'

function AuthForm({ signup }) {
  const requested = new URLSearchParams(window.location.search).get('next')
  const validTracking = /^\/account\/orders\/[a-f0-9-]{36}\/tracking$/.test(requested ?? '')
  const validReceipt = /^\/orders\/[a-f0-9-]{36}\/confirmation$/.test(requested ?? '')
  const next = ['/account/addresses', '/account/orders', '/account/settings', '/checkout'].includes(requested) || validTracking || validReceipt ? requested : '/account/profile'
  const suffix = next === '/account/profile' ? '' : '?next=' + encodeURIComponent(next)
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const data = Object.fromEntries(new FormData(event.currentTarget))
    if (signup && data.password !== data.confirm) {
      setError('The passwords don’t match.')
      return
    }
    delete data.confirm
    setError('')
    setBusy(true)
    try {
      await accountRequest(signup ? '/api/auth/register/' : '/api/auth/login/', { method: 'POST', data })
      window.location.assign(next)
    } catch (failure) {
      setError(failure.message)
      setBusy(false)
    }
  }
  return <>
    <h1>{signup ? 'Create an account' : 'Sign in'}</h1>
    <p>{signup ? 'Set up your Studio Shop demo account. Use test details, not a password you use elsewhere.' : 'Sign in to view and edit your Studio Shop profile.'}</p>
    <form className="account-form" onSubmit={submit}>
      {signup && <div className="account-grid">
        <label>First name<input name="first_name" autoComplete="given-name" required maxLength={150}/></label>
        <label>Last name <span>optional</span><input name="last_name" autoComplete="family-name" maxLength={150}/></label>
      </div>}
      <label>Email address<input name="email" type="email" autoComplete={signup ? 'email' : 'username'} required maxLength={254}/></label>
      <label>Password<input name="password" type={showPassword ? 'text' : 'password'} autoComplete={signup ? 'new-password' : 'current-password'} minLength={signup ? 8 : undefined} maxLength={256} required/></label>
      {signup && <label>Confirm password<input name="confirm" type={showPassword ? 'text' : 'password'} autoComplete="new-password" minLength={8} maxLength={256} required/></label>}
      <label className="account-show"><input type="checkbox" checked={showPassword} onChange={(event) => setShowPassword(event.target.checked)}/> Show password</label>
      {error && <p className="account-error" role="alert">{error}</p>}
      <button className="account-submit" type="submit" disabled={busy}>{busy ? 'Please wait…' : signup ? 'Create account' : 'Sign in'}</button>
    </form>
    <p className="account-alternate">{signup ? 'Already have an account? ' : 'New to Studio Shop? '}<a href={(signup ? '/login' : '/signup') + suffix}>{signup ? 'Sign in' : 'Create an account'}</a></p>
  </>
}

function ProfileForm({ onSaved }) {
  const [profile, setProfile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    accountRequest('/api/account/profile/', { signal: controller.signal }).then(({user}) => {
      if (!controller.signal.aborted) setProfile(user)
    }).catch((failure) => {
      if (controller.signal.aborted) return
      if (failure.status === 401) window.location.replace('/login')
      else setError(failure.message)
    })
    return () => controller.abort()
  }, [attempt])

  function change(event) {
    const { name, value } = event.target
    setNotice('')
    setProfile((previous) => ({ ...previous, [name]: value }))
  }

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setNotice('')
    setError('')
    try {
      const { user } = await accountRequest('/api/account/profile/', { method: 'PATCH', data: {
        first_name: profile.first_name, last_name: profile.last_name, phone: profile.phone,
      }})
      setProfile(user)
      onSaved(user)
      setNotice('Profile saved.')
    } catch (failure) {
      if (failure.status === 401) window.location.replace('/login')
      else setError(failure.message)
    } finally {
      setBusy(false)
    }
  }
  async function signOut() {
    if (busy) return
    setBusy(true)
    setNotice('')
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
    <h1>My profile</h1>
    {!profile ? (error
      ? <><p role="alert" className="account-error">{error}</p><button className="account-submit" type="button" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button></>
      : <p role="status">Loading your profile…</p>)
      : <>
        <p>Manage your Studio Shop contact details.</p>
        <form className="account-form" onSubmit={submit}>
          <label>Email address<input readOnly type="email" value={profile.email}/></label>
          <div className="account-grid">
            <label>First name<input name="first_name" autoComplete="given-name" required maxLength={150} value={profile.first_name} onChange={change}/></label>
            <label>Last name <span>optional</span><input name="last_name" autoComplete="family-name" maxLength={150} value={profile.last_name} onChange={change}/></label>
          </div>
          <label>Phone <span>optional</span><input name="phone" type="tel" autoComplete="tel" maxLength={32} value={profile.phone} onChange={change}/></label>
          {error && <p className="account-error" role="alert">{error}</p>}
          {notice && <p className="account-notice" role="status">{notice}</p>}
          <div className="account-actions"><button className="account-submit" type="submit" disabled={busy}>Save profile</button><button className="account-secondary" type="button" onClick={signOut} disabled={busy}>Sign out</button></div>
        </form>
      </>}
  </>
}

export default function AccountPage({ path, trackingId }) {
  const addressesPage = path === '/account/addresses'
  const ordersPage = path === '/account/orders' || Boolean(trackingId)
  const settingsPage = path === '/account/settings'
  const customerPage = addressesPage || ordersPage || settingsPage || path === '/account/profile'
  if (!customerPage) return <AccountFrame><main className="account-card">
    <p className="account-kicker">STUDIO SHOP / ACCOUNT</p><AuthForm signup={path === '/signup'}/>
  </main></AccountFrame>
  const active = ordersPage ? 'orders' : addressesPage ? 'addresses' : settingsPage ? 'settings' : 'profile'
  return <AccountShell active={active} loginPath={path} cardClass={ordersPage ? 'tracking-card' : addressesPage ? 'address-card' : ''}>
    {(setUser) => ordersPage ? <CustomerOrders trackingId={trackingId}/> : addressesPage ? <>
      {new URLSearchParams(window.location.search).get('next') === '/checkout' && <p><a href="/checkout">Back to checkout</a></p>}
      <AddressBook request={accountRequest}/>
    </> : settingsPage ? <AccountSettings/> : <ProfileForm onSaved={setUser}/>}
  </AccountShell>
}
