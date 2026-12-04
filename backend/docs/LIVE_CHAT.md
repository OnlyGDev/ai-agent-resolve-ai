# Resolve AI live support chat

Signed-in Studio Shop customers can open a chat, receive a local personalized welcome, send messages, reopen previous chats, and retry a failed reply. **Report an issue** sends a starter when AI is enabled; it asks for details without filing a ticket. Guests still have sample replies. The signed-in Tickets tab reads only the customer’s open and in-progress local tickets; the customer can submit a [reviewed local ticket](TICKET_HANDOFF.md), which queues for Zoho in the configured local demo when confirmed.

## Read the code in this order

1. `support_chat/urls.py` maps HTTP paths to class-based `apis.py`. Opening a chat saves its welcome in the same transaction. The client sends a repeat-safe key for both opens and messages.
2. `support_chat/services.py` saves the customer turn and reserves one generation. It calls the provider outside the database transaction, then saves the reply only if the attempt still owns the turn. Failed prompts remain in the transcript; retry does not recreate the prompt.
3. `support_chat/provider.py` loads the approved [Studio Shop knowledge and behavior](../support_chat/knowledge/STUDIO_SHOP_ASSISTANT.md) as instructions on each Responses API request. This is prompting, not training. Only a bounded window of messages is sent. No account profile, order record, token or ticket data is sent, and no tools are enabled. The UI tells the customer that OpenAI processes sent messages.
4. `support_chat/consumers.py` checks the session, browser origin, and conversation owner. The read-only WebSocket emits a revision notification; React fetches the new transcript over HTTP. Disconnecting does not stop persistence. The dev socket polls a narrow DB revision and rechecks the session, so it works across processes without Redis. Keep it local/low-traffic or replace polling with a shared push layer and rate limits for production.

## Run locally

From `backend/`, install the pinned requirements if needed, then run the main Django server (port 8000) and the WebSocket server (in a second terminal):

```sh
.venv/bin/python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8001 --reload --ws-max-size 4096
```

Vite proxies `/api` to 8000 and `/ws/support/` to 8001. Use the Vite storefront on port 5173. If the WebSocket server is off, the response from the HTTP send still displays the saved reply; other tabs can refresh.

In the private `backend/.env`, keep `OPENAI_API_KEY` secret and set `OPENAI_MODEL=gpt-6-luna` or leave the default. `SUPPORT_CHAT_AI_ENABLED=true` opts in to real, billable OpenAI replies; leave the example off. Use synthetic messages while testing. `SUPPORT_WEBSOCKET_ORIGINS` is an explicit allowlist (debug defaults to the trusted local frontend origins); configure HTTPS/WSS and exact origins for a deployment. There are no model changes or migrations in this slice.

Use `npm test`, `npm run lint`, and `npm run build` for the frontend. Backend coverage includes session and CSRF guards, per-customer isolation, idempotency, retry, disabled mode, ticket filtering, and the WebSocket origin/owner checks. Do not use a real customer account for provider smoke tests.

## Local verification

All 60 backend tests (including the WebSocket origin and ownership test) passed on isolated PostgreSQL. Six frontend tests, lint, and the build passed. The original OpenAI smoke request returned HTTP 401. After replacing the key, GPT-6 Luna successfully replied to a synthetic ticket-intake message. Live replies stayed disabled during the isolated retest. No ticket or external sync was attempted.

## Inspect records in Django admin

Use `/admin/` → **Support chat** or **Support tickets** to inspect conversations, messages and tickets. The tables are read-only even for superusers. Staff with view access to the appropriate model can see these records; an ordinary store customer cannot. No permissions are granted by registration, and no admin action creates a reply, a ticket or a Zoho sync.

Live replies were then enabled explicitly in the local development environment. A synthetic browser conversation received a genuine reply, and the storefront HTTP check verified that the reply persisted and could open a ticket draft without creating a ticket. A follow-up regression test verifies that an explicit ticket request opens the review even when the assistant words its offer differently. The full backend suite now passes 67 tests. Human live chat remains off. See the Zoho setup guide for the later outbound ticket integration.

## Wrap-up, ratings and closure

After an assistant reply, a customer can say “It is working now,” “Okay, it’s working,” or “That worked,” or tap **That fixed it**. A short “Yes, it’s good” confirms resolution only after the previous assistant reply explicitly asked if the fix worked. Existing active chats can use the same flow. Django saves the resolution and asks if they need anything else. **No, thanks** brings up five stars; asking for more help returns to the chat. A clear negative about the original issue does not count as saying no to more help.

Choosing a star saves a 1–5 rating, adds the goodbye, and marks that conversation **Closed** in one database transaction. Customers can still read it in Messages, but the server rejects new messages and reply retries for that chat. Starting a new chat is the way to ask a new question. Django admin shows feedback state, rating, and close time. Ending a conversation does not close an associated support ticket, and the fixed wrap-up messages do not call OpenAI or Zoho.

## Order tracking from the shared support launcher

**Get help** floats on every Studio Shop customer page, including cart, checkout, account, receipts and tracking. There is one support panel per page. On a verified receipt or tracking screen the launcher and **Get help with this order** both use that order context. When resuming another conversation, its own order reference is shown instead.

For a delayed, pending or missing-status order, the assistant first checks for an attached order. If there isn't one, it asks for the full reference or the first eight characters shown in My orders. Django searches only the signed-in customer's orders, asks for the full ID if a short reference is ambiguous, and uses the existing simulated tracking status. It never guesses a reason for delay. Order lookup turns are excluded from later OpenAI conversation context. Opening a ticket draft remains optional; no ticket is created automatically.
