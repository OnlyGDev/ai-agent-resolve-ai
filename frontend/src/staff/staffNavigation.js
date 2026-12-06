// Keep native link behavior for new tabs, downloads, fragments and exits.
export function isStaffNavigation(event, link, currentHref) {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey ||
      event.ctrlKey || event.shiftKey || event.altKey ||
      (link.target && link.target !== '_self') || link.hasAttribute('download')) return false
  const current = new URL(currentHref)
  const next = new URL(link.href, current)
  return next.origin === current.origin && !next.hash &&
    /^\/staff(?:\/|$)/.test(next.pathname)
}

// This is a display gate, not authorization. Django enforces administrator access.
export function canShowStaffWorkspace(isDevelopment, pageOrigin) {
  return isDevelopment || pageOrigin === 'https://resolveai.onlyg.dev'
}
