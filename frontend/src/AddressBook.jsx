import { useEffect, useState } from 'react'

const collection = '/api/account/addresses/'
const fields = [
  { name: 'label', label: 'Label', limit: 50, placeholder: 'Home or Studio' },
  { name: 'recipient', label: 'Recipient', limit: 120, required: true, autoComplete: 'name' },
  { name: 'line1', label: 'Address line 1', limit: 160, required: true, autoComplete: 'address-line1' },
  { name: 'line2', label: 'Address line 2', limit: 160, autoComplete: 'address-line2' },
  { name: 'city', label: 'City', limit: 100, required: true, autoComplete: 'address-level2' },
  { name: 'region', label: 'State or region', limit: 100, autoComplete: 'address-level1' },
  { name: 'postal_code', label: 'Postal code', limit: 24, autoComplete: 'postal-code' },
  { name: 'country_code', label: 'Country code', limit: 2, required: true, autoComplete: 'country', pattern: '[A-Za-z]{2}', placeholder: 'NG or CA' },
]

function AddressForm({ entry, onSave, onCancel, busy }) {
  return <form className="account-form address-form" onSubmit={onSave}>
    <h2>{entry.id ? 'Edit address' : 'New address'}</h2>
    <p>Use a two-letter country code, such as NG or CA. Use test details in this demo.</p>
    <div className="account-grid address-fields">
      {fields.map(({ name, label, limit, required, autoComplete, pattern, placeholder }) =>
        <label key={name}>{label}{!required && <> <span>optional</span></>}
          <input name={name} defaultValue={entry[name] ?? ''} autoComplete={autoComplete} maxLength={limit} required={required} pattern={pattern} placeholder={placeholder}/>
        </label>)}
    </div>
    <div className="account-actions"><button className="account-submit" type="submit" disabled={busy}>Save address</button><button className="account-secondary" type="button" onClick={onCancel} disabled={busy}>Cancel</button></div>
  </form>
}

export default function AddressBook({ request }) {
  const [addresses, setAddresses] = useState(null)
  const [entry, setEntry] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    request(collection, { signal: controller.signal }).then((payload) => {
      if (!controller.signal.aborted) setAddresses(payload.addresses)
    }).catch((failure) => {
      if (controller.signal.aborted) return
      if (failure.status === 401) window.location.replace('/login?next=%2Faccount%2Faddresses')
      else setError(failure.message)
    })
    return () => controller.abort()
  }, [request, attempt])

  function startEdit(value) {
    setError('')
    setNotice('')
    setConfirm(null)
    setEntry(value)
  }

  async function mutate(path, method, data, success) {
    if (busy) return
    setBusy(true)
    setNotice('')
    setError('')
    try {
      await request(path, { method, data })
      setEntry(null)
      setConfirm(null)
      setNotice(success)
      try {
        const payload = await request(collection)
        setAddresses(payload.addresses)
      } catch {
        setAddresses(null)
        setError('Saved, but the address list couldn’t refresh. Try again.')
      }
    } catch (failure) {
      if (failure.status === 401) window.location.replace('/login?next=%2Faccount%2Faddresses')
      else setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  function save(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    if (entry.id) mutate(collection + entry.id + '/', 'PATCH', data, 'Address updated.')
    else mutate(collection, 'POST', data, 'Address added.')
  }

  return <>
    <h1>Saved addresses</h1>
    <p>Manage where your Studio Shop demo orders would go.</p>
    {error && <p className="account-error" role="alert">{error}</p>}
    {notice && <p className="account-notice" role="status">{notice}</p>}
    {!addresses ? (error
      ? <button className="account-secondary" type="button" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button>
      : <p role="status">Loading addresses…</p>)
      : <>
        <div className="account-actions address-add"><button className="account-submit" type="button" onClick={() => startEdit({})} disabled={busy || entry !== null || addresses.length >= 20}>Add an address</button></div>
        {!addresses.length && <p>You haven’t saved any addresses yet.</p>}
        {addresses.length >= 20 && <p>You’ve reached the limit of 20 saved addresses.</p>}
        {entry && <AddressForm key={entry.id ?? 'new'} entry={entry} onSave={save} onCancel={() => setEntry(null)} busy={busy}/>}
        <ul className="address-list" aria-label="Your saved addresses">
          {addresses.map((item) => <li key={item.id}>
            <div className="address-title"><h2>{item.label || item.recipient}</h2>{item.is_default && <span className="address-default">Default</span>}</div>
            <address>{item.recipient}<br/>{item.line1}{item.line2 && <><br/>{item.line2}</>}<br/>{[item.city, item.region, item.postal_code].filter(Boolean).join(', ')}<br/>{item.country_code}</address>
            <div className="account-actions">
              <button className="account-secondary" type="button" onClick={() => startEdit(item)} disabled={busy}>Edit</button>
              {!item.is_default && <button className="account-secondary" type="button" onClick={() => mutate(collection + item.id + '/default/', 'POST', {}, 'Default address updated.')} disabled={busy}>Make default</button>}
              <button className="account-secondary" type="button" onClick={() => { setEntry(null); setConfirm(item.id); setError(''); setNotice('') }} disabled={busy}>Delete</button>
            </div>
            {confirm === item.id && <div className="address-confirm">
              <p>Delete this saved address? This removes it from your address book.</p>
              <div className="account-actions"><button className="account-submit" type="button" onClick={() => mutate(collection + item.id + '/', 'DELETE', {}, 'Address deleted.')} disabled={busy}>Confirm delete</button><button className="account-secondary" type="button" onClick={() => setConfirm(null)} disabled={busy}>Keep address</button></div>
            </div>}
          </li>)}
        </ul>
      </>}
  </>
}
