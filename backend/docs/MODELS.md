# Resolve AI backend model blueprint

**Status: custom user, customer profile, saved addresses, the first catalog slice, demo orders and simulated Shipment/TrackingEvent models are implemented and migrated in PostgreSQL.** The chat and support ticket foundation is implemented; chat and ticket endpoints are not. The original bootstrap SQLite database still has Django’s stock migrations and was left untouched. This plan assumes one demo store and one currency (USD). Add tenant scoping and multi-currency deliberately if the product needs them; do not imply they already exist.

## 1. Common rules

- Use Django's internal bigint primary keys and unique UUID public IDs for customer-facing orders, conversations and tickets. UUIDs are not authorization. Store timezone-aware timestamps; records that change get `updated_at`.
- All price/total fields use integer minor units and ISO currency. The server computes authoritative totals. Quantity must be positive; stock and amounts cannot be negative. Do not use floats.
- Ownership is server-assigned. Scope customer querysets before lookup, and check ownership of each referenced record. Use explicit customer/staff serializers. Never expose internal notes, integration payloads or agent traces to customers.
- Preserve order/item/shipment history and actor attribution. Archive catalog data rather than routinely deleting it; protect required historical relationships. Treat account deletion/anonymization as a deliberate later policy decision before handling real customer data.
- Put business workflows in service functions shared by the API and any agent tools. Use database constraints for row/uniqueness rules; use transaction-scoped service checks for cross-record invariants. Do not rely on serializer-only validation or on Django calling `full_clean()` automatically.

## 2. Phase 1: identity and permissions

| Model | Core fields and relationships | Integrity and access |
| --- | --- | --- |
| `accounts.User` | `AbstractUser`, email as login identifier, active flag, standard password/session fields | Remove username; set `USERNAME_FIELD = "email"`; implement a manager for user and superuser creation, and align the admin forms. Normalize trimmed email to lowercase consistently, use a unique field and a case-insensitive database uniqueness constraint. Create in `accounts/0001_initial`. |
| `CustomerProfile` | One-to-one user, display name, optional phone | Create transactionally with customer registration. Do not copy credentials or role flags. |
| `Address` | Customer FK, label, recipient, street, city, region, postal code, country code, default flag | One default per customer via conditional uniqueness; change the default atomically. Queries and edits require ownership. |

Use Django groups and explicit permissions for support staff and the application administrator. These permissions are distinct from Django's admin-site `is_staff` flag. Registration cannot assign groups. Use `settings.AUTH_USER_MODEL` in model relations and a swappable migration dependency where needed. Prefer session cookies with explicit CSRF on anonymous browser login and registration, as well as authenticated writes. Keep recovery responses neutral and use Django password validation.

## 3. Phase 2: catalog, demo orders, shipping

| Model | Core fields and relationships | Integrity and access |
| --- | --- | --- |
| `catalog.Category`, `Product` | Unique slugs; product has title, description, category FK, active state and image reference | Read only active categories/products publicly. Keep initial data consistent with the storefront's demo fixtures. |
| `ProductVariant` | Product FK, SKU, label, price, currency, stock, active state | SKU unique; non-negative price/stock. Public availability is not a reservation. |
| `orders.Order` | UUID, customer FK, fulfillment state, simulation flag, subtotal/shipping/total, currency, immutable address snapshot | Order list indexed by customer and creation time. Separate fulfillment from payment simulation. No external payments or card data. |
| `OrderItem` | Order FK, variant FK, name/SKU/variant snapshots, quantity, unit amount | Preserve the purchase-time price and labels even if the catalog changes. Quantities are positive. |
| `CheckoutRequest` | Customer FK, idempotency key, request fingerprint, result Order FK | Unique customer/key. Same key and payload returns the existing order; a different payload conflicts. |
| `shipping.Shipment`, `TrackingEvent` | Shipment belongs to Order, expected delivery date, optional demo tracking reference; events belong to Shipment, with state and event timestamp | Show tracking only to the order owner or authorized staff. Keep events ordered; index shipment and event time. Compute delay against expected date, not generated text. |

Demo checkout validates the owned address and variants, locks the affected stock rows in stable order on PostgreSQL, computes totals, and atomically creates snapshots, deducts stock and records the idempotency result. Use PostgreSQL transaction tests for competing checkouts, including duplicate submissions and one unit of stock for two customers.

## 4. Phase 3: conversations and support

| Model | Core fields and relationships | Integrity and access |
| --- | --- | --- |
| `support_chat.ChatConversation` | UUID, customer FK, optional owned order, start key and activity timestamps | Customer/start key is unique. A later API must derive the customer from the session. |
| `support_chat.ChatMessage` | Conversation FK, role, sequence, body, scoped client request ID, reply link, generation state and attempt lease | Stable ordering and at most one saved reply per customer turn. The welcome is the first assistant row; HTTP behavior is pending. |
| `support_tickets.SupportTicket` | UUID, local reference, customer, optional conversation/order, request key, subject, summary, category, status and optional Zoho ID | Unique scoped request key and external ID. No assignment, status transition service, or Zoho sync yet. |
| `TicketUpdate`, `InternalNote` | Ticket FK, actor, body, timestamps; public update may also record an allowed status change | Use separate records and serializers so internal notes cannot leak through customer request endpoints. |

Use the [backend workflow specification](BACKEND_PLAN.md#9-conversation-and-ticket-lifecycle) for allowed states and takeover behavior. The first end-to-end test is a seeded delayed order: its owner opens a conversation, staff sees the ticket, and the customer sees only public updates.

## 5. Later phases: agent, knowledge and reviewed actions

| Models | Purpose and rules |
| --- | --- |
| `AgentRun`, `ToolCall` | Tie each run to a conversation, initiating actor and bounded state. Store validated results, citations and usage; redact secrets and never store hidden reasoning. Link calls to runs and enforce per-run sequence uniqueness. |
| `KnowledgeDocument`, `KnowledgeVersion`, `KnowledgeChunk` | Draft/active policy documents; immutable versions and numbered chunks. Record source references, embedding model and dimensions. Add pgvector in this phase and activate only after successful indexing. |
| `ActionProposal`, `ApprovalDecision`, `ExecutionAttempt` | Proposed immutable action tied to its ticket/run; explicit permitted approver; attempts with retry key and result. Approval does not imply the action happened. If external execution is uncertain, reconcile before retrying. |
| `IntegrationConnection`, `AuditEvent` | Server-side destination metadata and secret reference, plus append-only redacted events with actor, action, target and correlation ID. No raw credentials in model output, admin exports or logs. |

Begin with mocks for external actions, then add bounded read tools, policy retrieval and a controlled approval flow. Real financial execution is outside the demo. See [backend operations and integration notes](BACKEND_PLAN.md) before configuring workers, embeddings or external credentials.

## 6. Migration and seed sequence

1. Keep `backend/db.sqlite3` unchanged. Use the dedicated local PostgreSQL database described in the [backend README](../README.md). Establish local application credentials before connecting Django; do not point the app at a shared or production database. Back up and devise an explicit migration if the legacy database contains data that must move. Do not flip `AUTH_USER_MODEL` on an already migrated database, fake migrations, or delete that database.
2. Add `accounts` to installed apps, define `accounts.User`, set `AUTH_USER_MODEL = "accounts.User"`, and generate the first accounts migration on the new database. Keep the custom user in `0001_initial`; add related profile/address models in a follow-up migration where useful. Generate and commit migrations with their model changes.
3. Add catalog, orders, shipping, conversations, support, then later apps in that dependency order. For each phase, inspect `makemigrations`, `migrate --plan` and `sqlmigrate <app> <migration>` output where useful. Apply and test from a fresh PostgreSQL database and, once applicable, from the prior schema.
4. Add an idempotent, local-demo-only `seed_demo` command in the relevant phase. Guard against use on non-demo databases and test repeat runs. Use stable synthetic identifiers, no copied customer data, and no integration calls. Start with the homepage's four products, two distinct customers, and one delayed order. Expand to the broader scenarios in the backend plan once the first journey works.
5. Run `python manage.py check`, `python manage.py makemigrations --check --dry-run` and `python manage.py test` against the intended environment. Record applied migrations, verification and remaining gaps before connecting frontend flows.

## 7. Acceptance gates before wiring the UI

- **Identity:** duplicate email casing rejected; registration cannot grant staff permissions; session/CSRF checks and neutral recovery behavior pass.
- **Commerce:** ownership guards reject cross-customer order and address access; snapshots survive later edits; totals match server prices; oversell and idempotency tests pass.
- **Support:** customers cannot attach another customer's order; staff-only notes never serialize publicly; escalation deduplicates; staff takeover pauses automation.
- **Later:** active policy version is cited, nothing executes without the required approval, and failed or unknown outcomes never appear as successful.

**First backend slice:** the custom user and PostgreSQL migration are complete. Customer profile, saved addresses and initial auth endpoints are implemented and permission-tested. Cart and transactional checkout are implemented. Order history and tracking are implemented. Next: an order-linked support conversation. Password recovery is still pending. Do not scaffold the agent or other empty apps yet.
