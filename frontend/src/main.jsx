import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import Storefront from './Storefront.jsx'
import AccountPage from './AccountPage.jsx'
import CommercePage from './CommercePage.jsx'
import { SupportLauncherProvider } from './SupportLauncher.jsx'

const path = window.location.pathname.replace(/\/$/, '')
const trackingId = path.match(/^\/account\/orders\/([a-f0-9-]{36})\/tracking$/)?.[1]
const accountPage = ['/login', '/signup', '/account', '/account/profile', '/account/addresses', '/account/orders', '/account/settings'].includes(path) || Boolean(trackingId)

const orderId = path.match(/^\/orders\/([a-f0-9-]{36})\/confirmation$/)?.[1]
const commercePage = path === '/cart' || path === '/checkout' || Boolean(orderId)

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <SupportLauncherProvider>{accountPage ? <AccountPage trackingId={trackingId} path={path === '/account' ? '/account/profile' : path} /> : commercePage ? <CommercePage path={path} orderId={orderId}/> : <Storefront />}</SupportLauncherProvider>
  </StrictMode>,
)
