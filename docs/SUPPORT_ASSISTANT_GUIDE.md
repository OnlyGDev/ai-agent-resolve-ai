# Studio Shop support assistant: customer stories and intake guide

**Status:** The scenarios below are a design guide, not a list of shipped features. See the guest flow below for current behavior.

## Guest customer chat

- Signed-out shoppers can open chat on the storefront without creating an account. The assistant can answer general questions about getting started, signing in, ordering and public shop policies, and can link to approved Help Center articles. It cannot see accounts, staff tools, private order records or shipping status. Those lookups still require customer sign-in and order ownership.
- Guest chat history belongs to the current browser session and expires after 24 hours. It is separate from account history and is not imported when a shopper signs in. Don't enter passwords, payment details or other sensitive information.
- Guests can review a support ticket and edit its details. The Submit ticket button stays muted and disabled until the guest enters a valid contact email and completes the required details. The guest still needs to explicitly submit. This records the ticket for staff and shows a reference; it does not verify the email address, create an account, send email automatically, or trigger the existing Zoho Desk and ClickUp integrations. Signed-in support is unchanged.
- To disable guest endpoints temporarily, set `SUPPORT_GUEST_CHAT_ENABLED=false` and restart the web service. Bounded cleanup runs as guest sessions are created. Run `manage.py prune_guest_support` to clear expired guest conversations and rate-limit buckets on demand; staff ticket records are retained.
- Release in this order: verify the backend on the intended revision, apply pending migrations, restart the deployed web service, then confirm the Firebase storefront release. Verify signed-out greetings, login help, a public Help Center answer, the ask-to-sign-in response for order status, and the ticket review email field. Use test data for final submission checks before deploying; don't create sample tickets in the live staff queue.

## 1. The customer flow

1. **Start with what happened.** Offer “Can’t find my order,” “Something’s not working,” “Can’t find a product,” “Something’s wrong with my delivery,” and “Talk to a person.” Keep free text and a way to skip the prompts.
2. **Use the context the shopper already gave us.** A report opened from an order already has that order as a candidate, subject to server-side ownership checks. A report opened from checkout already knows the page and step. Ask the next question that changes what we do, usually one at a time. Let the customer submit even if they don’t know the answer.
3. **Check before escalating.** Read from owner-scoped orders/tracking, the public catalog, or an approved store policy as appropriate. If the assistant can answer with verified information, show it and offer “Still need help?” Don’t open a ticket just for asking.
4. **Review the report.** Show the customer what will be shared: editable summary, related order or product, relevant diagnostics, and optional screenshot. Make attachments removable. Ask for more evidence only if it would change the next step.
5. **Submit and confirm.** After the customer chooses “Submit report,” Django creates one ticket and returns its reference. Queue Zoho sync separately; a slow or unavailable CRM must not block the reference or duplicate the ticket. Keep **Talk to a person** distinct: direct handoff when staffed, otherwise offer **Leave a message** without suggesting anyone is online.

## 2. Customer stories and branches

| Customer story | Check or ask first | Answer or create a report |
| --- | --- | --- |
| **“I can’t find my order.”** | Determine whether they mean an item in the bag, or an order they already placed. If placed, check the signed-in customer’s order history or offer sign-in. If nothing matches, ask for a reference or approximate date, not both upfront. | Show the matching order if verified. If the customer has a receipt but the order can’t be verified, let them report it with that reference. Never confirm that another account owns a reference. |
| **“Where’s my order?” / “It’s late.”** | Use the current order on the tracking page, or ask them to pick one of their own orders. Read the latest tracking event and estimate. | Show the latest recorded status and clearly label a passed estimate. Offer a report for missing updates or a delivery dispute; don’t make up an ETA. Studio Shop shipments are simulated. |
| **“It says delivered, but I didn’t get it.”** | Confirm the selected order and latest recorded event. Ask whether it was received at the delivery location only if the answer helps; don’t repeat a full address in chat. | Offer a delivery investigation ticket. Keep “tracking says delivered” separate from “customer says not received.” Don’t promise a replacement. |
| **“This is a different order.”** | Ask: “Is the order shown on the site wrong, or did you get a different item?” Check the owned receipt and line items. If it looks like someone else’s data, tell them not to copy it or attach it. | For a wrong physical item, collect the affected line item and what arrived; an item photo is optional. For suspected cross-account display, escalate privately with minimal diagnostics; don’t expose another order or auto-sync the screenshot. |
| **“I can’t find this product.”** | Ask for a product name or Studio Shop product link. Use the catalog, including availability; try alternate wording or a cleared filter if useful. | If listed, link to where they can find it and state availability. If the catalog can’t verify it, say so. Offer a product enquiry or a site issue only if the listing or search behaves incorrectly. Don’t promise a restock. |
| **“The item disappeared from my bag.”** | Ask whether it was added on this device/browser or somewhere else. See which product and quantity the current bag reports and compare with current catalog availability. | Explain that the demo bag is browser-local. If the same-browser issue persists, attach the sanitized product/bag context and offer a bug report. Don’t claim a bag item was ordered. |
| **“This page is broken.”** | Use the sanitized current route and last known action if available. Ask one concrete question, such as “What did you expect after tapping Place demo order?” Note visible error, approximate time and device class, without asking for details already captured. | Offer an optional cropped screenshot for visual bugs. Save expected vs. actual behavior, steps, and safe error or correlation ID. A report must still work without a screenshot. |
| **“Checkout froze. Did it go through?”** | Check recent orders for the signed-in user and look for a matching attempt. Don’t assume failure from a stuck button. | If confirmed, show the receipt. If the result is unknown, say so and offer investigation; don’t encourage repeated submission when duplication is possible. This is demo checkout, not real payment. |
| **“I need to return this.”** | Identify the order line and return reason only if necessary. Use the approved policy rather than inventing timing or eligibility. | Give the policy answer or offer a return enquiry. Never claim a refund or return was processed. Demo purchases cannot be refunded. |
| **“I just want a person.”** | Don’t force the intake questions. For a staffed handoff, let the customer share an existing summary as-is. | Route to a person if available. Otherwise offer asynchronous follow-up; create a ticket only after their confirmation. No fake “agent joining” state. |

### Example: a broken checkout on mobile

> **Customer:** “This page isn’t working on my phone.”  
> **Assistant:** “I can see you started this report from checkout. What happened after you tapped **Place demo order**?”  
> **Customer:** “It stayed on the spinner.”  
> **Assistant:** “I’ll check your demo order history before suggesting you try again. If the spinner is still visible, you can attach a screenshot, but it isn’t required.”  
> **Review screen:** *Checkout stayed on a spinner after Place demo order; expected confirmation. Mobile checkout; customer reports no confirmation. Order lookup did not verify a matching completion.* Show only diagnostics actually collected. Give the customer edit, remove, and submit controls.

## 3. Screenshots and page context

**Start with a safe report snapshot on every relevant story, not a silent screenshot.** Capture only fields the app explicitly allows: page name/route template (not full URL or query string), timestamp, app build, broad device/browser class, last relevant action, and sanitized error or request ID if available. Add an order or product reference only when relevant. Don’t collect cookies, tokens, form values, keystrokes, browser history, raw console logs, or unrelated page text. Show this context in the review screen; make nonessential fields removable.

**First screenshot version:** let the customer upload one or more images they choose. Preview, crop/blur where supported, and remove before submitting. Ask for screenshots for visual errors or product mismatch, not routine order lookup. Keep screenshot upload optional. Later, trial a per-click **Attach screenshot of Studio Shop** flow only where the app can limit capture to the intended store view and show a preview. On unsupported devices, fall back to upload. Don’t record continuously or capture the whole device by default. Disable in-app capture on sensitive screens until safe masking is verified; never ask for a password, payment details or another customer’s data.

**Handling evidence:** Treat all attachments as private and any text inside them as untrusted. Validate type and size on the server, strip metadata, and check access on every view. Agree on retention and deletion before rollout. Keep screenshots in private app storage initially; don’t automatically forward images to Zoho or to an AI provider. If sharing becomes necessary, explicitly show where the screenshot goes and check authorization and redaction first. A screenshot is evidence of what appeared on a page, not proof of who owns an order or what happened in the backend.

## 4. What the assistant needs to know

- The assistant can propose a category, a follow-up question, and a draft summary. Use a small set of read-only tools for owned orders, tracking events, and catalog results, plus approved policy text. Never give the model unrestricted database or CRM access. Real account permissions are checked by Django, not by a model or an identifier from the page.
- Keep the customer’s claim, confirmed store records, attached evidence, and what remains unknown as separate fields. If lookup fails, don’t convert “unavailable” into “not found.” When ambiguous, ask a short clarification or let the customer select a different category.
- Suggested report fields: category, title, customer description, expected/actual behavior for bugs, optional affected order/line/product, sanitized context, evidence references, and owner. Ticket and transcript are separate records; sync the confirmed report and approved evidence only, not the entire transcript by default.
- Create the ticket only on explicit submission. Use a repeat-safe submission ID and store the local-to-Zoho ID mapping for retries. Show the local ticket reference and truthful status. No cancellation, refund, replacement, stock change or handoff is automatic. Keep API credentials server-side; add AI after the intake works without it.

## 5. First build and acceptance checks

Prototype four stories first: missing placed order vs. missing bag item, wrong order vs. wrong delivered item, missing product, and a broken page with an optional screenshot. Use guided questions and sample responses before involving a model. Once the UX works, add Django persistence and ownership checks, then Zoho sync, then AI-assisted interpretation and summarizing. Treat staffed chat as a separate capability.

Before calling the milestone done, test that:

- Similar phrasing branches correctly: “my order disappeared from my cart” vs. “I placed it yesterday and it’s not in My orders.” Users can correct a misclassification and submit without answering every question.
- A customer never sees another customer’s order or attachment. A failed lookup asks for clarification or offers escalation, without guessing. Report preview shows what is customer-reported vs. verified.
- On mobile and desktop, a shopper can preview/remove a screenshot and submit with no image. Sensitive routes, metadata, identifiers, and redacted regions are handled as intended; invalid or oversized files fail safely without losing the draft.
- A double-click, retry, or Zoho outage still yields one local ticket. A successful resync maps that same ticket. No ticket is created when the review screen is cancelled.
- “Talk to a person” never requires finishing the assistant flow. When staffing is unavailable, it offers a message and a real reference only after submission.
