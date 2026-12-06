import { StrictMode, Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import Storefront from './Storefront.jsx'
import AccountPage from './AccountPage.jsx'
import CommercePage from './CommercePage.jsx'
import { SupportLauncherProvider } from './SupportLauncher.jsx'
import { canShowStaffWorkspace } from './staff/staffNavigation.js'

const path = window.location.pathname.replace(/\/$/, '')
// The public Firebase preview stays browse-only. Django authorizes every staff request.
const isStaff = /^\/staff(?:\/|$)/.test(path)
const StaffPreview = isStaff && canShowStaffWorkspace(import.meta.env.DEV, window.location.origin)
  ? lazy(() => import('./staff/OperationsDashboard.jsx'))
  : null
const trackingId = path.match(/^\/account\/orders\/([a-f0-9-]{36})\/tracking$/)?.[1]
const accountPage = ['/login', '/signup', '/account', '/account/profile', '/account/addresses', '/account/orders', '/account/settings'].includes(path) || Boolean(trackingId)

const orderId = path.match(/^\/orders\/([a-f0-9-]{36})\/confirmation$/)?.[1]
const commercePage = path === '/cart' || path === '/checkout' || Boolean(orderId)

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {isStaff ? (
      StaffPreview ? (
        <Suspense fallback={<p role="status">Loading staff workspace…</p>}>
          <StaffPreview />
        </Suspense>
      ) : <main><h1>Staff workspace unavailable</h1></main>
    ) : (
      <SupportLauncherProvider>{accountPage ? <AccountPage trackingId={trackingId} path={path === '/account' ? '/account/profile' : path} /> : commercePage ? <CommercePage path={path} orderId={orderId}/> : <Storefront />}</SupportLauncherProvider>
    )}
  </StrictMode>,
)
