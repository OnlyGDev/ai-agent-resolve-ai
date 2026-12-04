export function wantsTicketReview(message, recentlyOffered) {
  const normalized = message.trim().toLowerCase().replace(/[.!?]+$/, '').trim()
  if (/^(?:(?:yes|please|sure)[, ]+)?(?:draft|create|open|file) (?:me )?(?:a |the )?(?:support )?ticket(?: (?:for|on) (?:this|that|it))?(?: please)?$/.test(normalized)) return true
  return recentlyOffered && /^(?:yes|yes[, ]+please|sure|go ahead|please do)$/.test(normalized)
}
