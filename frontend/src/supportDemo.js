export const maxMessageLength = 500

export const supportTopics = [
  { id: 'issue', emoji: '🛠️', label: 'Report an issue', question: 'I’d like to report an issue.' },
  { id: 'tracking', emoji: '📦', label: 'Track an order', question: 'Where is my order?' },
  { id: 'returns', emoji: '↩️', label: 'Returns & refunds', question: 'Can I return an item?' },
  { id: 'team', emoji: '💬', label: 'Talk to support', question: 'Can I talk to someone?' },
]

export function cleanSupportMessage(value) {
  return value.trim().slice(0, maxMessageLength)
}

const ordersLink = { href: '/account/orders', label: 'Go to my orders' }

export function supportReply(topic, order) {
  if (topic === 'issue') return { text: 'What happened? Tell me what you were trying to do and what went wrong. This preview won’t file a ticket.' }
  if (topic === 'tracking') {
    if (!order) return { text: 'Open My orders to see your demo orders and their simulated delivery updates.', link: ordersLink }
    const note = order.tracking?.is_delayed ? ' The demo delivery estimate has passed.' : ''
    return {
      text: order.tracking?.label
        ? 'The tracking page shows “' + order.tracking.label + '” for this demo order.' + note
        : 'Open tracking to see the latest update for this demo order.',
      link: { href: '/account/orders/' + order.id + '/tracking', label: 'View tracking' },
    }
  }
  if (topic === 'returns') return { text: 'Studio Shop is a demo, so no purchases, returns, or refunds are processed. For an existing demo order, you can still review its receipt in My orders.', link: ordersLink }
  if (topic === 'team') return { text: 'This is a preview of the support experience. There’s no live team connected, and no ticket or message was sent.' }
  return { text: 'This preview doesn’t read or answer free-form messages. Try one of the suggested topics below to see a sample reply.' }
}

export const demoSupportTickets = [
  { id: 'DEMO-001', subject: 'Trouble opening tracking', status: 'open', label: 'Pending' },
  { id: 'DEMO-002', subject: 'Closed sample', status: 'closed', label: 'Closed' },
]

export function activeSupportTickets(tickets) {
  return tickets.filter(({ status }) => status === 'open' || status === 'in_progress')
}
