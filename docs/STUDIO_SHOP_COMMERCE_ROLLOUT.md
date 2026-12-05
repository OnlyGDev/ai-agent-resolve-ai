# Studio Shop demo commerce
The custom storefront at `https://resolveai.onlyg.dev` supports saved addresses,
simulated checkout, receipts, My Orders, and shipment tracking for signed-in
customers. The default Firebase URL remains browse-only. There are no real
payments, card details, shipping labels, or carrier calls.

## VPS routing
Nginx allowlists the address, demo checkout, and customer order routes and
their exact verbs for the custom origin. Writes require the existing Django
session and CSRF token, and checkout uses the browser's idempotency key to
avoid duplicate orders. Read and write rate limits are separate. Django
checks ownership for receipts, addresses, and tracking. The development-only
delayed-order creation endpoint is not public. The existing pre-provisioned
synthetic orders are available through the normal owner-scoped views.

## Release checks
Check sign-in, a saved test address, checkout, receipt, My Orders, and tracking.
Retry with the same idempotency key and confirm there is only one demo order.
A second customer must not be able to read it. Verify that fallback Firebase
and unauthenticated requests cannot use the customer routes. Run mutations
with a dedicated synthetic account; remove only the smoke-test records and
restore its inventory reservation if testing against the live demo.

Django is still deployed manually to the VPS and managed by Supervisor.
This release does not change Zoho sync or start automatic backend deployment.
