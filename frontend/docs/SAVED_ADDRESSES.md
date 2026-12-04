# Studio Shop saved addresses

**Implemented December 4, 2026.** Sign in, open **Account → Saved addresses**, and add a synthetic shipping address. The [demo checkout](DEMO_CHECKOUT.md) now uses this address book.

## Behavior

- Customers can list, add, edit, delete and select a default for **their own** addresses. A customer cannot read or change another user's address, even with its UUID.
- The first address becomes the default. Changing the default clears the previous selection. Deleting the default promotes the oldest remaining address; deleting the last address leaves no default.
- Save up to 20 addresses. Recipient, address line 1, city and a two-letter country code are required. Label, line 2, region and postal code are optional. Country code is normalized to uppercase; this does not validate postal deliverability.
- There are no carrier calls or real shipments. Use test data only. Demo checkout copies the shipping address into the order; edits to saved addresses do not rewrite historical orders.

## Data and API

`accounts.0003_address` adds a UUID-addressed record linked to the user. PostgreSQL enforces at most one default per user. Each mutation locks the customer's row and changes defaults within a transaction, including simultaneous first-address creation. Only the current session determines the owner. Mutations require CSRF and responses are not cacheable.

| Method and path | Behavior |
| --- | --- |
| GET /api/account/addresses/ | List current customer's addresses, default first. |
| POST /api/account/addresses/ | Add an address. |
| GET, PATCH, DELETE /api/account/addresses/{uuid}/ | Read, update or remove an owned address. Non-owned and missing addresses both return 404. |
| POST /api/account/addresses/{uuid}/default/ | Make an owned address the default. |

## Run and verify

Run Django and Vite as described in the [project README](../../README.md). Ensure migrations are current with `python manage.py migrate --check` from the backend. The address book is at http://localhost:5173/account/addresses.

All 24 backend tests passed in a temporary PostgreSQL test database, including a concurrent-create test. The fast SQLite suite passed with that PostgreSQL-specific test skipped. Frontend lint and build passed. Chrome in mobile emulation verified sign-up return navigation, adding and editing two addresses, switching defaults, persistence after reload, deletion and replacement default. The synthetic browser-test account and its addresses were removed.
