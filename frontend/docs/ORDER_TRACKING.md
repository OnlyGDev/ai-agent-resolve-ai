# Studio Shop order history and tracking

**Implemented December 4, 2026.** No carriers, webhooks, shipping labels, or real shipments are connected.

## Try it locally

1. On the development Mac, open http://localhost:5173, sign in, and select **Account → My orders**.
2. Choose **View order** for the receipt or **Track order** for its demo timeline. Orders appear newest first, with 20 per page.
3. For a delayed example, save a test address and choose **Open delayed demo order** at the bottom of My orders. This adds one example to your account. Reopening it reuses the same order and does not change inventory. The example is only available in debug mode on the local `resolve_ai_dev` database.

## How the status works

- A new demo checkout records **Order placed** and a demo estimate five days after the order. The migration gives earlier placed demo orders the same baseline from their actual creation timestamps.
- Tracking displays the stored events in time order: Order placed, Preparing, Dispatched, Out for delivery and Delivered, when present. Events do **not** advance automatically. The delayed example has Order placed, Preparing and Dispatched, with a past estimate.
- The server displays **Delayed** if the estimate is in the past and the latest event is neither Delivered nor Cancelled. Delay is calculated from the stored data, not inserted as an event. Missing tracking is shown as unavailable; the app does not invent subsequent events.

## Data and endpoints

`shipping.0001_initial` adds one Shipment per Order and timestamped TrackingEvent rows. `shipping.0002_initialize_demo_shipments` initializes tracking for earlier placed demo orders. New checkout creates both the order and first tracking event in one transaction. Only demo information is stored; tracking is not a public carrier lookup.

| Method and path | Behavior |
| --- | --- |
| GET /api/orders/ | Owner-only paginated order summaries and latest tracking status. |
| GET /api/orders/{uuid}/ | Owner-only receipt and purchase snapshots. |
| GET /api/orders/{uuid}/tracking/ | Owner-only estimate, status and ordered timeline. |
| POST /api/orders/demo-delayed/ | Local-only, CSRF-protected delayed fixture using an owned saved address. |

Authenticated users trying another customer's UUID get the same 404 as a missing order. No shipping address details appear in the summary or tracking payload.

## Verification and next step

See the [account workspace guide](ACCOUNT_WORKSPACE.md) for delivery filters. The `GET /api/orders/` endpoint accepts `status=all|processing|in_transit|delivered|cancelled` and filters before pagination.

All 37 automated tests passed in an isolated PostgreSQL database, including privacy, initial event, delayed-state calculation, delivered override and repeatable fixture creation. Frontend lint/build passed. Mobile Chrome verified account navigation, the saved-address requirement, the delayed timeline, and the link between order history, receipt and tracking. The synthetic browser-test account and order were removed.

**Get help with this order** opens the [frontend-only support assistant](SUPPORT_ASSISTANT_UI.md). Next: connect it to a persistent support conversation. The conversation should attach only the signed-in customer's order and use the stored tracking events as evidence.
