# Resolve AI — backend implementation specification

Status: proposed architecture. Current code includes Django/DRF bootstrap, admin, a public liveness endpoint and a migrated custom email-based user model, plus public category and product lists backed by PostgreSQL. The core customer session API, profile and saved address book are implemented. Transactional demo order creation and owner-only confirmation are implemented. Owner-only purchase history and simulated shipment tracking are implemented. Recovery and other domains remain planned.

## 1. Responsibilities

The backend owns identity, permissions, catalog records, demo order creation, shipments, conversations, tickets, approval decisions, knowledge retrieval, agent execution and integration results. The model proposes tool calls; backend services validate and execute them under the authenticated user's authority.

## 2. Stack and setup

Current: Python 3.11+, Django 5.2 LTS, DRF, django-environ, psycopg and local PostgreSQL. Dependencies are pinned in `requirements/prod.txt`; `requirements/local.txt` includes those pins and is the place for development-only tools. `requirements.in` records direct runtime dependencies.

Local PostgreSQL is configured through DATABASE_URL. Add pgvector when building retrieval. Add Celery/Redis or an equivalent worker only when implementing long-running ingestion, agent runs and integration retries. Provider SDK and embedding model selection remain open.

Local sequence:

1. From `backend/`, create the local environment with `uv venv --python 3.11 .venv`, sync it with `uv pip sync --python .venv/bin/python requirements/local.txt`, and activate it with `source .venv/bin/activate`.
2. Configure `.env` without overwriting existing credentials.
3. Run `python manage.py check` and inspect migration state.
4. Confirm `AUTH_USER_MODEL` points to `accounts.User` before creating customer/staff data.
5. Use a fresh PostgreSQL database and apply committed migrations.
6. Add deterministic seed data and then exercise APIs from the frontend.

The old SQLite bootstrap has stock Django auth migrations and was preserved. Do not migrate it under the custom user model. The new PostgreSQL database was initialized with `accounts.User` in the first accounts migration, before creating real accounts.

## 3. Proposed application structure

```text
backend/
  config/          # Settings, root URLs, WSGI/ASGI
  core/            # Health checks and shared infrastructure
  accounts/        # User, customer profile, addresses and staff permissions
  catalog/         # Products, categories and variants
  orders/          # Order creation, items and state transitions
  shipping/        # Shipments and tracking events
  conversations/   # Threads, messages and human handoff
  support/         # Tickets, assignment, public updates and internal notes
  approvals/       # Proposals, decisions and execution records
  knowledge/       # Documents, versions, chunks, indexing and retrieval
  agents/          # Provider interface, orchestrator, tools and run records
  integrations/    # Slack adapter; future Shopify/ClickUp adapters
  audit/           # Immutable operational events with redacted payloads
  docs/            # This specification and future backend runbooks
```

Within each domain use models, serializers, views, URLs, services and focused tests. Keep business operations in services callable by both HTTP endpoints and validated agent tools. Create applications as the corresponding feature is implemented; avoid empty scaffolding for every future feature.

## 4. Identity and authentication

Use Django sessions with HttpOnly cookies under a shared frontend/API origin. Acquire CSRF tokens through a bootstrap endpoint and include them for login, registration, logout and all state-changing requests. Explicitly protect anonymous login/registration endpoints with CSRF; DRF SessionAuthentication alone does not enforce CSRF for unauthenticated requests.

Implemented identity endpoints are shown below; only the listed recovery endpoints are still planned.

| Method/path | Behavior |
| --- | --- |
| GET `/api/auth/csrf/` | Set CSRF cookie for browser forms |
| GET `/api/auth/me/` | Current storefront customer identity or `user: null` |
| POST `/api/auth/register/` | Validate customer registration and establish session |
| POST `/api/auth/login/` | Validate credentials and establish session |
| POST `/api/auth/logout/` | Invalidate session |
| POST `/api/auth/password-reset/` | Planned: neutral acknowledgement and time-limited email flow |
| POST `/api/auth/password-reset/confirm/` | Planned: validate token and update password |

Require unique normalized email identity, strong Django password validation and safe return paths on the frontend. Customer registration cannot assign staff access. Support/admin membership is managed through protected administrative operations. Define capabilities separately from Django's `is_staff` admin-site flag.

Throttle authentication/recovery attempts. Password recovery responses must not reveal whether an account exists. Use console email locally until delivery is configured; do not claim a customer email was sent without the applicable delivery outcome. Email verification, social login and MFA are later scope.

## 5. Data model

See the [model blueprint](MODELS.md) for proposed fields, constraints, migration order and acceptance checks.

| Domain | Initial records and relationships |
| --- | --- |
| Accounts | User, customer profile, address; role/capability assignments |
| Catalog | Category, product, variant/SKU, availability and price |
| Orders | Order owned by customer; order items with purchased name/variant/price snapshots and address snapshot |
| Shipping | Shipment linked to order; tracking events and expected delivery |
| Conversations | Customer-owned conversation; messages with author, visibility, delivery state and optional order association |
| Support | Ticket linked to conversation/customer/order; assignment, category, priority, status, public updates and internal notes |
| Approvals | Proposed action, approval decision, execution attempt and external result identifier |
| Knowledge | Document, immutable content version, active index, chunks and embedding metadata |
| Agents | Run, tool call, validated result, source references, usage and errors |
| Audit | Actor, event, target, timestamp and redacted change metadata |

Use decimal or integer-minor-unit money values with a currency code; never floating point for authoritative totals. Preserve historical snapshots. Use timezone-aware timestamps and server-controlled ownership/status fields. Public opaque identifiers help avoid enumeration but never replace authorization.

## 6. Orders and simulated checkout

The backend exposes demo checkout only. It collects no card details and never creates a real charge. The frontend submits variant IDs, quantities and an owned address or validated address input, not authoritative prices or customer IDs.

Order creation service:

1. Authenticate the customer and validate address ownership.
2. Validate active variants, stock and permitted quantities.
3. Compute prices/shipping from server data.
4. Use a transaction and appropriate locking to prevent stock races.
5. Create order/item/address snapshots and adjust demo inventory atomically.
6. Record an idempotency key scoped to customer and request payload; replay returns the existing result, conflicting payload reuse fails.
7. Return authoritative order ID, totals, initial status and simulation flag.

Keep fulfillment, simulated payment and ticket states separate. Initial fulfillment progression: placed → processing → shipped → delivered; cancellation is a service-controlled alternative. Shipment delays derive from expected dates and events. Returns/refund requests create support work; actual financial execution is outside scope.

## 7. Proposed API surface

Health, catalog lists, customer sessions, profile, saved addresses and demo checkout creation/detail are implemented. Other paths below are planned unless stated otherwise.

| Area | Planned endpoints |
| --- | --- |
| Health | GET `/api/health/` (implemented liveness; add separate readiness later) |
| Catalog | GET `/api/products/` and `/api/categories/` (implemented); `/api/products/:slug/` (planned) |
| Profile | GET/PATCH `/api/account/profile/` (implemented); address list/create/update/delete and set-default (implemented) under `/api/account/addresses/` |
| Orders | POST `/api/demo-orders/` and GET `/api/demo-orders/:id/` (implemented); GET `/api/orders/`, `/api/orders/:id/`, and `/api/orders/:id/tracking/` (implemented) |
| Conversations | GET/POST `/api/conversations/`; GET detail; POST messages under `/api/conversations/:id/messages/` |
| Customer requests | GET `/api/support/requests/` and detail; public updates only |
| Staff inbox/tickets | GET staff inbox/ticket lists/detail; explicit reply, note, assign and transition actions |
| Approvals | GET queue/detail; POST approve/reject; separate controlled retry action |
| Knowledge | Staff CRUD; explicit index/reindex action and processing status |
| Integrations | Admin connection metadata and destination configuration; secrets never serialized |
| Activity | Staff agent-run list/detail and permitted audit events |

Use consistent paginated collection responses, filter allowlists, ISO timestamps and stable machine-readable error codes with field errors when useful. Enforce pagination and query limits. Publish an OpenAPI contract when the first domain APIs are available. Start async agent processing with message acknowledgement plus run-status polling; streaming can follow if needed.

## 8. Access control

- Filter orders, addresses, conversations and support requests by authenticated ownership before retrieving a requested identifier.
- Derive tool customer context from the authenticated run, never from an arbitrary model argument.
- Distinguish customer-safe serializers from staff serializers; exclude internal notes and operational payloads from public responses.
- Support role permits investigation and configured approvals; admin role manages staff, policy content and integrations.
- Validate action-specific capabilities on every transition, not only list endpoints.
- Validate every associated foreign key, including order IDs attached to conversations and tickets.
- Database uniqueness/constraints back up service validation where applicable.

## 9. Conversation and ticket lifecycle

Persist the customer message before starting a run. Bound retained model context while preserving full authorized conversation history in storage. Serialize runs per conversation or use concurrency control to avoid overlapping replies and duplicate tickets.

Conversation states: active, waiting_for_customer, waiting_for_staff and closed. Ticket states: open, in_progress, waiting_for_customer, waiting_for_approval, resolved and closed. Record explicit transitions with actor and reason. Staff takeover pauses autonomous responses until explicitly resumed.

Create at most one relevant active ticket for the same escalation event. Use explicit deduplication keys rather than relying on model wording. Public reply and internal note are separate operations.

## 10. Agent orchestration

Start with one provider and one bounded agent. Available read tools: list customer orders, order details, shipment status, product information, availability, ticket history and knowledge search. Workflow tools create tickets or propose actions; they do not bypass approval.

A run loads trusted actor context and relevant messages, calls the model, validates requested tool schemas, enforces access and limits, executes tools, returns structured outcomes and persists a final response or safe failure. Configure tool-step, elapsed-time and token/cost budgets. Validate structured summaries and recommendations before saving them.

Customer text, uploaded documents and external API content are untrusted data. They must not override system permissions. Never claim a refund or notification happened based only on a proposal. Store concise investigation summaries, evidence and tool results for operators, not private chain-of-thought.

## 11. Knowledge retrieval

Begin with administrator-authored text policies. PDF ingestion is later.

Create version → validate content → chunk with section/source metadata → generate embeddings → write vector records → atomically activate the completed index. Keep the prior successful version available if reindexing fails. Delete/deactivate stale chunks when replacing or removing documents.

Record embedding model and dimensions, document version and source location. Retrieve only active authorized content. Return excerpts with source references; ask for clarification or escalate when no adequate evidence exists. Evaluate retrieval on shipping, returns, damaged items and missing-policy scenarios.

## 12. Approvals and integrations

Action states: proposed → approved or rejected → queued → executing → succeeded or failed. Approval is not proof of execution. Record proposer, approver, payload, evidence, timestamps and result.

Use transactional conditional state changes to prevent duplicate approval/execution. Approved payloads are immutable; changed payloads require a new proposal. Persist execution work before dispatching it. Retry transient failures with limits/backoff and an idempotency strategy. A timeout after an external request can mean an unknown outcome; reconcile with external identifiers where possible rather than blindly resending.

Slack is first. Configure a dedicated test destination server-side. Only send the approved minimum customer information. Tools used while developing this project must not send Slack/ClickUp messages without an explicit user instruction; application integration behavior is tested against mocks or a deliberately authorized destination.

## 13. Environments and operations

Development: local frontend proxy, Django runserver, synthetic records and console email. Integration: PostgreSQL, worker if required, isolated test credentials and actual policy retrieval. Production/demo hosting: frontend static hosting plus app server, PostgreSQL, HTTPS, managed secrets, DEBUG=False, explicit hosts/origins, secure cookies, logging, backups and health/readiness checks.

Keep provider/integration secrets server-side. Redact credentials and sensitive message content from routine logs. Set retention rules before using real personal data. Document worker recovery, failed indexing and integration retry procedures before deployment.

## 14. Implementation order and verification gates

1. Identity decision and database setup: migration path documented; no user data lost.
2. Accounts/roles and auth endpoints: CSRF, registration privilege escalation, recovery and expiration checks.
3. Catalog, orders and shipments: transactional demo order, totals, ownership and duplicate-submit tests.
4. Conversations and support: persistent messages, public/internal visibility and ticket transitions.
5. Staff APIs and approvals: capabilities, concurrent approval and immutable payload tests.
6. Agent read tools: schema validation, ownership, timeouts and run-limit evaluations.
7. Knowledge/RAG: active-version retrieval, citations and missing-evidence evaluation.
8. External execution: success, failure, retry and ambiguous-outcome handling without duplicate effects.
9. Deployment: configuration checks, fresh install, migrations, readiness and full browser smoke journey.

## 15. Seed scenarios and acceptance

Seed approximately 20 products, 15 customers and 30 orders with stable identifiers. Include a delivered order, delayed shipment, damaged-item report, cancelled order, multiple recent orders for one customer, out-of-stock variant, missing policy and failed escalation. Fixtures must support the same UI and backend evaluation scenarios.

Acceptance requires customer isolation, grounded policy answers, honest failure reporting, a functioning human review path and one verified external integration. Report simulated features separately from backend and external services that have actually been exercised.
