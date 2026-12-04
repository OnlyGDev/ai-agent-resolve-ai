# Resolve AI — product overview and delivery plan

Status: runnable foundation and demo storefront homepage. Planned behavior is not implemented unless noted in the current implementation section.

## 1. Product overview

Resolve AI is an ecommerce customer support platform. Customers browse a demo storefront, view orders and get help. Support staff review conversations, inspect order evidence and approve proposed actions. Administrators maintain policies and integration settings.

The product demonstrates a complete customer-service journey: an order leads to a question, the agent investigates business records and policies, and a support representative handles any action requiring review.

The storefront is a supporting product experience. The central business value is accurate investigation and accountable resolution.

## 2. Brand and data

Use **Demo Store** as a temporary storefront label. A final brand is undecided. Do not imply affiliation with a business named Nova Store or describe this as a replica of an existing business.

Use synthetic products, accounts, orders and shipment events. Display a visible demo notice. A portfolio description must identify the application as an independently built demonstration.

## 3. Roles

| Role | Main activities |
| --- | --- |
| Visitor | Browse catalog, read policies, create an account or sign in |
| Customer | Manage their profile, simulate an order, view their orders, chat with support and track requests |
| Support representative | Review assigned conversations and tickets, reply, inspect evidence and review permitted actions |
| Administrator | Manage policies, staff access, integrations and agent settings; inspect audit history |

## 4. Scope

### Initial experience

- Responsive storefront, product listing and details.
- Customer sign-up, sign-in, password recovery and account area.
- Cart and **simulated checkout** to make the order journey understandable.
- Order confirmation, history, details and tracking.
- Support widget and full conversation view with order context.
- Customer support requests and resolution updates.
- Staff inbox, ticket details, approvals and knowledge management.
- Agent investigation using validated tools and policy retrieval.
- Approved Slack notifications and observable execution results.

### Boundaries

Simulated checkout is a deliberate expansion of the original browse-and-support scope, requested to show order placement. It does not collect card details, charge money, send packages or issue refunds. This flow is implemented with a transactional demo-order API.

No real payment provider, shipping purchase, financial refund, marketplace, multi-store tenancy or advanced warehouse system is required initially. Shopify and ClickUp adapters are later work. Guest browsing is supported; checkout and order support require customer sign-in. Guest checkout is deferred.

## 5. End-to-end journeys

### A. New customer places a demo order

Home → catalog → product/variant → add to cart → cart → sign up or sign in → demo checkout → confirmation → order details → tracking.

### B. Returning customer checks a delivery

Sign in → account orders → order details → tracking → ask support about this order → conversation.

### C. Customer requests help with a delayed order

Order details → report a problem → conversation prefilled with order context → backend verifies order ownership and shipment → policy retrieval → support ticket and proposed resolution → staff review → confirmed update to the customer.

### D. Staff resolves a case

Staff sign-in → inbox → ticket → inspect conversation, order and cited policy → reply or review action → approve/reject → inspect execution result → resolve ticket → customer sees update.

### E. Administrator updates a policy

Staff sign-in → knowledge base → create/edit document → processing → indexed or failed → inspect source preview → verify retrieval uses the active version.

## 6. Technical direction

- React with JavaScript, Vite and Node 26 for the web app.
- React Router for navigation; CSS variables and reusable UI primitives for the initial design system.
- Django 5.2 LTS and DRF for business APIs, authentication and staff administration.
- Session authentication under a shared origin; Django CSRF protection for writes.
- SQLite for bootstrap; PostgreSQL before business-model and retrieval integration, pgvector for RAG.
- A single bounded agent with schema-validated tools and persisted execution records.
- Add background workers when ingestion and long-running agent work require them.

## 7. Delivery milestones

| Milestone | Deliverable | Review gate |
| --- | --- | --- |
| 0. Foundation | React/Django bootstrap and planning documents | Build, lint and API health check pass |
| 1. Visual foundation | App shells, navigation, reusable components, demo fixtures | Responsive layout and visual direction reviewed |
| 2. Customer accounts | Sign-in/up/recovery and account screens in prototype mode | Can click every auth path and see error/empty states |
| 3. Shopping and orders | Catalog, cart, demo checkout, confirmation, history and tracking | A demo order appears consistently across screens |
| 4. Customer support | Widget, conversation and request history | Can follow delayed-order case into a support request |
| 5. Staff workspace | Inbox, ticket detail, approvals, knowledge and settings | Can complete the same case from the staff side |
| 6. Backend foundations | Identity, roles, database, domain models, seed data and contracts | Ownership and role checks verified |
| 7. Connected application | Replace mocks with real APIs one flow at a time | Customer and staff journeys persist across sessions |
| 8. Agent and workflows | Tool calling, RAG, approvals, Slack and audit records | Evaluation scenarios pass with verified action outcomes |
| 9. Release | Deployment, final documentation and demonstration | Deployment checklist, smoke checks and limitations recorded |

Milestones 1–5 are UI-first. They must visibly identify simulated behavior. Backend contract planning can proceed alongside them, but fake responses must not be presented as a working AI service.

## 8. Definition of done

- A customer can sign in and access only their own orders and conversations.
- The shopping demo and support flow form one coherent experience.
- The agent retrieves real seeded records and cites active policy sources.
- Ambiguous questions lead to clarification rather than invented answers.
- Staff can review tickets, approve/reject actions and see actual execution results.
- Failed integrations remain failed and can be retried without duplicate side effects.
- Core access control and workflow transitions have meaningful automated tests.
- UI works on mobile and desktop, with keyboard access and useful error states.
- Local setup and deployment are documented and reproducible.

## 9. Current implementation

Implemented: React/Vite and Django/DRF foundation, public health endpoint, dependency locks, Node 26 configuration, and an email-based user model migrated in local PostgreSQL. The demo homepage now replaces the starter screen at `/`. It includes mobile navigation, local search and category filters, four PostgreSQL-backed sample products and their local image URLs, product and policy previews, and a [support assistant preview](../frontend/docs/SUPPORT_ASSISTANT_UI.md) with scripted replies. The storefront is named Studio Shop. Customers can register, sign in, edit their profiles and manage their own [saved addresses](../frontend/docs/SAVED_ADDRESSES.md). See the [customer accounts milestone](../frontend/docs/CUSTOMER_ACCOUNTS.md). See the [homepage checks](../frontend/docs/STOREFRONT_HOMEPAGE.md).

Studio Shop also has a browser bag, authenticated [demo checkout](../frontend/docs/DEMO_CHECKOUT.md), a private order confirmation, and [owner-only order history and demo tracking](../frontend/docs/ORDER_TRACKING.md).

Pending: dedicated catalog and product routes, password recovery, the support workspace, additional business models, AI, integrations and deployment.

## 10. Immediate next step

The signed-in profile, saved address book, cart and checkout are complete. Order history and demo tracking are complete. The support assistant UI is available on the storefront, receipt and tracking pages. Next, connect it to a persistent customer support conversation. Password recovery is still required before a public rollout. The homepage is complete; this does not mark the full visual foundation or staff shell complete.
