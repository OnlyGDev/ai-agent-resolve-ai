# Studio Shop support assistant UI

**Current:** Signed-in customers use Django for saved conversations and active tickets. **Report an issue** opens a chat and, if AI replies are enabled, asks for details without filing a ticket. Guest chat remains a page-session preview. The notes below describe that guest preview. See the [live chat guide](../../backend/docs/LIVE_CHAT.md) for the real message flow and setup.

## What shipped

The support assistant now uses **Home**, **Messages**, and **Tickets** tabs based on the reference layout. Home puts **Resume latest chat** beside **Start a chat** when an unfinished conversation exists. It skips closed chats. The **Messages** tab is the only history entry point; topic shortcuts are inside a conversation, and **Open tickets** stays on Home. Messages holds separate in-memory demo chats and lets shoppers reopen them. Tickets starts with an empty state and has an explicitly labeled optional sample. The open view excludes resolved/closed entries and shows only open or in-progress tickets. The tab state returns to Home when the panel closes; the chats remain until the shopper leaves or refreshes the page.

The storefront's **Get help** launcher, **Explore support**, and **Order help** buttons open a responsive support chat. A loaded tracking page and receipt offer **Get help with this order**. Only data already loaded by those private order screens is passed in locally: the order ID and, on tracking, its displayed status. The assistant makes no support or order lookup requests.

The chat has suggested topics for tracking, returns and contacting support, plus a free-text composer. Topic replies are scripted. Typed messages are shown as plain text and get a generic demo response. The transcript stays in React memory, survives closing and reopening on the same page, and resets when leaving or refreshing. No message is sent, persisted or fed into a model. The preview never creates tickets or claims to take action.

## How to run and verify

1. Start the existing Studio Shop dev servers as described in the [project README](../../README.md). No new environment values, migrations or packages are necessary.
2. At `http://localhost:5173/`, open **Get help**, start a chat, and use a topic shortcut inside it. Send a test message, open **All messages**, and reopen the chat. In **Tickets**, preview the pending sample and confirm closed tickets do not show. Try keyboard arrows between tabs, Escape to close, and refresh to confirm the chats reset.
3. Sign in to a demo account, open a receipt or tracking view, then choose **Get help with this order**. Check that the short order ID matches; the tracking page's reply should reflect its displayed status.
4. From `frontend/`, run `npm test`, `npm run lint`, and `npm run build`.

Verified: all five frontend tests, lint, and the production build passed. Headless Chrome checked the desktop storefront entry points, native dialog keyboard focus and escape, free text, no chat requests, and transcript reset. Mobile Chrome checked receipt and tracking using synthetic responses without writing orders to the database.

Next: replace the scripted replies with an authenticated, order-linked conversation. Persistent messages, ticket creation, staff inbox and any AI integration are separate milestones.

The support welcome and quick-action labels use decorative emojis; the visible text remains the accessible label. Account screens and persisted messages are unchanged.

The floating **Get help** button uses its own sitewide styles rather than relying on the homepage theme. Check for white text on dark green and a visible keyboard focus ring on both the homepage and account or cart screens.
