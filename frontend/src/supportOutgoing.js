// Keep the local echo until this same client submission appears in the API snapshot.
export function visibleSupportMessages(messages, chatId, outgoing) {
  if (!outgoing || outgoing.chatId !== chatId ||
      messages.some((message) => message.client_message_id === outgoing.key)) return messages
  return [...messages, { id: `outgoing-${outgoing.key}`, role: 'customer', text: outgoing.text }]
}
