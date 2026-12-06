const KEY = 'studio-shop.staff-theme'

export function readStaffTheme(browser) {
  try {
    const stored = browser.localStorage.getItem(KEY)
    if (stored === 'light' || stored === 'dark') return stored
  } catch {
    // The switch still works for the current page in restricted browsers.
  }
  return browser.matchMedia?.('(prefers-color-scheme: dark)')?.matches ? 'dark' : 'light'
}

export function saveStaffTheme(browser, theme) {
  if (theme !== 'light' && theme !== 'dark') return
  try { browser.localStorage.setItem(KEY, theme) } catch { /* storage can be unavailable */ }
}
