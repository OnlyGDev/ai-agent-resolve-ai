# Studio Shop cart and demo checkout

**Status: implemented and verified locally on December 4, 2026.** No payment, card details, shipments, refunds or emails are involved.

## Customer flow

1. Add an available product on the homepage. **Bag** opens `/cart`, where a shopper can change quantities or remove items. The browser stores product slugs and quantities only; it does not store prices, addresses or credentials in the bag.
2. Select **Demo checkout**. If signed out, sign in or create an account and return to `/checkout` with the bag intact.
3. Choose a saved shipping address. The default is preselected. If the address book is empty, add an address and return to checkout. Demo shipping is free.
4. Review the total and choose **Place demo order**. The private confirmation can be refreshed. The browser removes the purchased quantities only after the API confirms the order.

## Backend and failure handling

`orders.0001_initial` adds Order and OrderItem. `POST /api/demo-orders/` takes an owned address UUID, product slugs and quantities, the displayed total in cents, and an `Idempotency-Key` UUID header. It requires a signed-in customer and CSRF. The server re-reads prices and availability, locks stock rows on PostgreSQL, and writes the order, snapshots and stock decrement in one transaction. A changed price, invalid address or insufficient stock does not create an order. `GET /api/demo-orders/{uuid}/` returns only the owner's receipt, including the address and purchase-time item prices.

The checkout key is scoped to the customer. Repeating the same request returns its existing order; reusing the key with a changed payload conflicts. If the browser cannot tell whether checkout succeeded, it keeps the same key and request in the current tab's session storage for an explicit retry. The server never treats the displayed total as an authoritative price, but uses it to detect changes before placing an order.

## Verification and remaining work

- Thirty automated tests passed in a temporary PostgreSQL database, including order ownership, address ownership, price and stock validation, replay protection, and two customers competing for the last unit.
- Frontend lint and build passed. Mobile Chrome verified add, quantity changes, sign-up return, saved address selection, confirmation refresh, and an empty bag after success. The synthetic Checkout test account, order and non-featured test product were cleaned up.
- To try it locally: run Django and Vite, browse to http://localhost:5173 and use synthetic details. Existing saved addresses continue to work.
- [Order history and demo tracking](ORDER_TRACKING.md) now follow confirmation, including a delayed scenario. Real carrier tracking and payments are not implemented.
