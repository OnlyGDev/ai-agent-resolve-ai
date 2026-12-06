# Studio Shop staff operations

The local staff workspace is available at http://localhost:5173/staff/. It
replaces the earlier role-switching preview: one real administrator, one
dashboard, one assistant. The storefront still uses customer accounts;
customers and ordinary staff cannot access the operations API.

## Start and sign in

1. Run the local Django server on port 8000 and Vite on port 5173.
2. Open /staff/. If signed out, you are taken to /staff/login/. Sign in with
   the same local superuser as Django Admin. If needed, create a **local**
   superuser after verifying the database, using manage.py createsuperuser.
   Never send passwords in chat or store them in frontend files.
3. Choose a period above the sales cards. The dashboard uses the store
   time zone (Africa/Lagos by default). The date range is inclusive of
   today and does not count orders with timestamps in the future.

## Navigation and data

| Page | What you can see |
| --- | --- |
| Overview | Gross demo sales, item subtotal, shipping, order counts, sales by day, and attention queues. |
| Orders | Recent demo orders with status, amounts, estimated delivery, and a read-only detail panel. |
| Support | Open and in-progress tickets, their sync state, and a read-only detail panel. |
| Integrations | Local data connection, Zoho link availability, and unconfigured integrations and payment features. |

Gross demo sales are the sum of the recorded order totals, not payment
volume, net profit, or refunds. Cancelled orders are counted separately and
excluded from gross sales. Currencies are reported separately. Attention
queues use current operational status and do not change with the sales date
range. A synced ticket opens in Zoho only when its numeric ID and a trusted
portal URL template are present. Otherwise the local detail remains available.

## Resolve AI

Click **Ask Resolve AI** to open the assistant drawer. Suggested prompts
cover today’s business, the last two weeks, attention today, and open
tickets. The model selects one read-only tool; Django supplies the numbers
and records. No ticket body, order record, or tool result is sent back to
the model. The UI produces the answer cards from the server data. If the
provider is unavailable you can still use the dashboard. No assignment,
refund, wallet, or write integration is implemented.

## Configuration

The workspace is development-only in React. Django enables
STAFF_OPERATIONS_ENABLED by default in debug mode; it defaults to off in
production. STAFF_OPERATIONS_TIME_ZONE sets the store calendar. For real
Zoho links, set STAFF_ZOHO_TICKET_URL_TEMPLATE to the actual Zoho portal’s
HTTPS ticket-detail URL with its numeric ID replaced by {ticket_id}. Do not
guess the portal route. No new Zoho ticket is sent or fetched by this UI.

The assistant needs the existing local SUPPORT_CHAT_AI_ENABLED setting and
OpenAI credentials. The customer-facing RAG flag is independent. Before
enabling this publicly, review admin access, shared rate limits, and portal
configuration, then run real browser sign-in and assistant checks again.

## Products and restock questions

Products reports units left per active SKU, the most ordered variants over
the last 14 store-calendar days, and a Restock watch list. Zero means out of
stock; one to three units is low stock. Demand uses units from non-cancelled
demo orders, not page visits. Use **“Do we need to restock any items?”** in the
assistant for the same live inventory view. The assistant cannot change
stock, create purchase orders, or suggest a reorder quantity.

Stock is not inferred from sales. Checkout already checks and decrements the
stored variant stock in a transaction; buying five units from a balance of
five leaves zero. The staff report only reads that balance. This update does
not seed inventory or change existing quantities.

## Theme

Use the **Dark mode** switch on admin sign-in or in the staff header. The
first visit follows the device preference. An explicit choice is saved for
the current browser and applies only to the staff workspace, including the
assistant and detail panels. It does not change the storefront, customer
accounts, or public Help Center.

## Live staff workspace

The production build exposes the sign-in screen at
https://resolveai.onlyg.dev/staff/ only. The default Firebase preview remains
browse-only. Set STAFF_OPERATIONS_ENABLED=true on the VPS and route only the
staff API methods through Nginx for the custom storefront origin. Django
requires an active superuser for all staff data and preserves the CSRF guard
on staff sign-in and assistant requests. The browser gate is not authorization.
