# Resolve AI — frontend experience specification

Status: the demo homepage at `/` is implemented. See the [homepage milestone](STOREFRONT_HOMEPAGE.md) for current behavior and tests. The sign-in, signup, profile and [saved address](SAVED_ADDRESSES.md) routes are implemented and connected to Django. See [customer accounts](CUSTOMER_ACCOUNTS.md) for scope and testing. The [cart, demo checkout and order confirmation](DEMO_CHECKOUT.md) are also implemented. The [order history and tracking pages](ORDER_TRACKING.md) are also implemented. Remaining routes below are planned.

## 1. Experience overview

Build two connected interfaces in one React application: a customer storefront and a staff support workspace. The customer should understand what they bought, where it is and how to get help. Staff should understand the issue, the evidence and the next action without switching between disconnected screens.

Start with a complete clickable prototype using a shared set of synthetic records. Then replace prototype services with Django APIs without rebuilding the page layouts.

Use “Demo Store” as a temporary name. Mark the environment as a demonstration and all checkout behavior as simulated.

## 2. Page inventory

### Public storefront and authentication

| Route | Page | Main content and actions |
| --- | --- | --- |
| `/` | Homepage | Store navigation, hero, categories, featured products, support entry and footer |
| `/products` | Catalog | Search, category/availability filters, sorting, product cards and pagination |
| `/products/:slug` | Product details | Images, description, price, stock, variants, quantity, add to cart and policy links |
| `/cart` | Cart | Line items, selected variants, quantities, remove controls, demo totals and checkout CTA |
| `/login` | Customer sign-in | Email, password, show password, sign-in, recovery and sign-up link |
| `/signup` | Customer registration | Name, email, password, confirmation and terms acknowledgement |
| `/forgot-password` | Recovery request | Email input and neutral confirmation |
| `/reset-password/:uid/:token` | Reset password | New password, confirmation and invalid/expired-link state |
| `/policies/:slug` | Policy detail | Shipping, returns/refunds, privacy or terms with effective date |
| `/help` | Help center | Policy links, FAQs and support entry |

### Signed-in customer area

| Route | Page | Main content and actions |
| --- | --- | --- |
| `/checkout` | Demo checkout | Address form, delivery summary, order totals and explicit simulation notice |
| `/orders/:orderId/confirmation` | Confirmation | Order number, summary, expected delivery, view order and continue shopping |
| `/account` | Account overview | Customer greeting, recent orders, open requests and profile links |
| `/account/profile` | Profile | Name, email display, contact details and save feedback |
| `/account/addresses` | Addresses | Address list, add/edit/delete and default selection |
| `/account/orders` | Order history | Status filter, order number/date/total, item preview and view details |
| `/account/orders/:orderId` | Order details | Items, totals, address snapshot, shipment summary and ask-support CTA |
| `/account/orders/:orderId/tracking` | Tracking | Current status, estimated date and dated shipment events |
| `/account/support` | Support requests | Open/resolved requests and linked conversations |
| `/account/support/:ticketId` | Request details | Customer-safe summary, status, updates and conversation link |
| `/support/conversations/:conversationId` | Full conversation | Message history, composer, related order and handoff status |

### Staff workspace

| Route | Page | Main content and actions |
| --- | --- | --- |
| `/staff/login` | Staff sign-in | Shared identity service; staff access required |
| `/staff` | Overview | Open tickets, pending approvals, failed executions and recent work |
| `/staff/inbox` | Support inbox | Conversation/ticket list, filters, assignment and unread state |
| `/staff/tickets/:ticketId` | Ticket workspace | Conversation, customer/order panel, evidence, summary, action proposals and activity |
| `/staff/approvals` | Approval queue | Pending actions, target, reason, evidence, approve/reject and execution state |
| `/staff/knowledge` | Knowledge list | Documents, version, indexing status and create action |
| `/staff/knowledge/new` | Create knowledge | Title, category, text content and save/index action |
| `/staff/knowledge/:documentId` | Knowledge detail | Content editor, source preview, versions and indexing errors |
| `/staff/integrations` | Integrations | Slack connection state, approved destination and failures; credentials stay server-side |
| `/staff/activity` | Activity | Agent runs, validated tool calls, results, duration and errors |
| `/staff/settings` | Settings | Staff profile; admin-only agent limits and staff management sections |

Also provide not-found, forbidden and session-expired views. All collection/detail routes need loading, empty, failed and unavailable-record states.

## 3. Homepage and storefront layout

### Header

Store logo, shop/category links, search entry, help link, account and cart count. On mobile, use a collapsible navigation menu with an accessible label. Signed-in users see an account menu; visitors see a sign-in action.

### Homepage, top to bottom

1. Small demo environment notice.
2. Header and primary navigation.
3. Hero with a short brand statement and “Shop products” CTA.
4. Category tiles linking to filtered catalog results.
5. Featured product grid using the same records as the catalog.
6. A short shipping/returns/support information strip linking to policies.
7. Support callout explaining where to get order help.
8. Footer with help, policies, account and demo disclosure.
9. Floating support launcher, visible on customer-facing routes.

No invented review counts, customer testimonials or claims of live commercial activity.

### Catalog and product details

Persist search/filter/sort in URL parameters so navigation and browser Back behave correctly. Show the result count and a clear-filters action. Product cards expose image, name, price, availability and a product-detail link.

On product detail, require a valid available variant before adding to cart. Disable unavailable combinations and quantities beyond stock. Show confirmation after adding with links to view cart or continue browsing. Avoid implying that stock is reserved until the backend actually creates the order.

## 4. Authentication in detail

### Visitor behavior

Visitors can browse products, policies and generic help. Account, checkout and order-specific support redirect to sign-in with a validated same-origin return path. Preserve the cart during sign-in.

### Sign-up

1. Visitor opens registration.
2. Enter name, email, password and confirmation.
3. Show inline validation and a submission state; prevent repeated submissions.
4. Backend validates the account. Initial planned policy: registration creates a customer account and signs them in; email verification is deferred and must not be shown as completed.
5. Load the authenticated profile and return to intended checkout or account overview.
6. Display actionable validation errors without clearing unrelated fields.

Staff roles cannot be selected through registration. Staff accounts are provisioned by an administrator.

### Sign-in

1. Bootstrap session state through the current-user endpoint; show a loading state rather than briefly rendering protected pages.
2. Submit credentials with CSRF protection.
3. Invalid credentials show a generic error; preserve email and clear the password when appropriate.
4. On success, refresh the current-user state and follow the safe return path.
5. Customer login defaults to account overview. Staff login defaults to the inbox after role validation.
6. A customer attempting a staff route sees forbidden access, not a staff navigation shell.

### Password recovery

Submit email → show the same confirmation whether or not the email exists → backend sends a time-limited link → reset form validates matching passwords → success links to sign-in. Expired/invalid links offer another recovery request. Prototype mode displays a labelled simulated reset-link action instead of claiming email delivery.

### Logout and expiration

Logout uses a CSRF-protected POST, invalidates the server session and clears user-scoped frontend state. On session expiration, preserve an unsent support draft locally for that session only, route to sign-in and restore the safe destination. Clear cached private data and prototype records when switching users. Do not store passwords or pretend authentication tokens in localStorage.

## 5. Cart, checkout and order placement

### Cart

Show image/name/variant, unit price, quantity and line total. Quantity changes recalculate totals. Removing the last item produces an empty-cart screen with a catalog link. Totals use one documented demo currency and integer minor units; fixture and API calculations must agree.

### Demo checkout

1. Require sign-in and a nonempty cart.
2. Choose or enter a delivery address with field validation.
3. Show item summary, demo shipping fee and final total before submission.
4. Display “Demo order — no payment will be taken.” Do not render real card-entry fields.
5. Submit with an in-progress state and duplicate-submission protection.
6. On failure preserve the cart and address inputs, show the reason and offer retry.
7. On confirmed success clear the cart and navigate to confirmation.

During the prototype this creates an in-memory demo order. After backend integration, only the server response confirms creation and supplies authoritative totals, identifier and status.

### Order confirmation and history

Confirmation shows the newly created order and links to its details. That same order must immediately appear in history. History supports no-orders, loading and failure states. Detail screens snapshot purchased names, variants, prices and shipping address so later product/profile changes do not rewrite the order.

### Order detail and tracking

Use a clear progress summary plus dated tracking events. Delivery status, payment simulation and support-request status are separate concepts. A late shipment is identified by the expected date and event history rather than a fabricated carrier message.

“Get help with this order” starts a conversation with the order attached. Do not automatically send a complaint on behalf of the customer; let them choose an issue or type a message.

Cancellation and return/refund buttons start a support request. They must not claim an order was cancelled or a refund issued.

## 6. Support experience

### Launcher and conversation

Implemented: [support assistant UI preview](SUPPORT_ASSISTANT_UI.md) on home, receipt and tracking. The notes below describe the future connected experience.

A visitor can read policy FAQs; order questions require sign-in. On opening the widget, show a welcome state and suggested actions such as tracking an order or asking about returns. A signed-in customer can choose one of their orders.

Messages display author, timestamp, pending/sent/failed state and retry when appropriate. Provide useful working text while processing; do not expose hidden model reasoning. Assistant policy answers link to customer-visible sources. When information is missing, ask for clarification.

Widget and full-page conversation share one conversation store. Navigating between them must preserve history. Close/minimize must remain keyboard accessible and restore focus to the launcher.

### Handoff

After confirmed ticket creation, show a linked request and “Waiting for support” status. When a representative takes over, pause autonomous replies and identify staff messages. Internal notes, staff-only evidence and execution payloads never appear in the customer view.

## 7. Staff experience

Use a persistent sidebar: Overview, Inbox, Approvals, Knowledge, Integrations, Activity and Settings. Restrict administration sections by role.

Ticket workspace: left conversation/list context; center thread and reply composer; right customer, order, policy evidence and action panel. Stack panels sensibly on smaller screens. Clearly distinguish public reply from internal note before submission.

Approval detail must show what will happen, target destination, evidence, proposer and current status. Rejection requires a short reason. Approval starts execution; “approved” and “completed” are different states. Disable stale actions and refresh after conflicts.

Knowledge processing states: draft, queued, processing, indexed and failed. A save acknowledgement must not imply retrieval is already using the new content.

Activity shows operational traces and concise evidence-based summaries, not private chain-of-thought. Integration settings display connection metadata only; secrets are configured on the server.

## 8. Design and accessibility

Create shared tokens for colors, type scale, spacing, borders, radii and focus states. Use a consistent product-image ratio and restrained surfaces. Separate customer storefront navigation from staff navigation while sharing basic components.

Required primitives: buttons, labelled inputs, selects, validation messages, cards, badges, modal/drawer, toast, tabs, tables, pagination, skeletons, empty states and error panels.

Support keyboard navigation, visible focus, labelled forms, readable contrast and reduced motion. Manage focus in dialogs and announce async form status. Do not rely on color alone for statuses. Review at approximately 375px, 768px and 1440px widths.

## 9. Proposed source structure

```text
src/
  app/              # Router, providers, session bootstrap, protected layouts
  components/       # Shared visual primitives
  layouts/          # Storefront, account and staff shells
  features/
    auth/
    catalog/
    cart/
    checkout/
    orders/
    support/
    staff/
    knowledge/
    integrations/
  services/         # HTTP client and feature adapters
  mocks/            # Shared deterministic fixtures and prototype adapter
  styles/           # Tokens and global styles
  utils/            # Formatting and safe return-path helpers
```

Use React Router for routes. Start with React context for session/cart and a service abstraction for prototype records. Introduce TanStack Query when connecting server data. Add libraries when their features are needed, rather than installing the entire future stack at once.

## 10. Prototype rules

One shared dataset must connect customer accounts, products, orders, shipments, conversations, tickets and approvals. Provide delayed, delivered, damaged and ambiguous-order scenarios. Include a labelled role/account selector only in development prototype mode.

Local UI access controls demonstrate navigation only; Django remains the authorization boundary after integration. Prototype data is synthetic. Keep simulated auth and mutations in memory; a reset restores fixtures. Reload reset behavior must be documented. Never show fake integration success or fabricated AI responses as live executions.

## 11. Build order and acceptance

1. **Shell and homepage:** design tokens, responsive navigation, footer, homepage and route placeholders. All primary links go to a deliberate destination.
2. **Authentication and account:** forms, route guards, account layout and recovery states. Demonstrate signed-out, customer and staff navigation.
3. **Catalog and shopping:** listing, detail, cart, demo checkout and confirmation. Variant/quantity validation and totals remain consistent.
4. **Orders:** history, detail and tracking. Newly placed demo order can be opened from history.
5. **Customer support:** widget, full conversation, request list and request detail. The same order follows the case throughout.
6. **Staff workflow:** inbox, ticket, approvals and human reply. Complete a delayed-order case from customer report through staff resolution.
7. **Administration:** knowledge, integration status, activity and settings. Show failure/processing/empty states as well as happy paths.
8. **API integration:** replace each prototype adapter with real calls; verify session expiration, access errors, retries and source attribution.

Review each stage visually before moving on. Automated checks should target consequential behavior: safe return paths, order totals, duplicate order submission, ownership failures and approval outcomes once connected.

## 12. First UI review script

Open home → browse category → open a product → select variant → add to cart → sign up → complete demo checkout → open confirmation → view tracking → ask about the order → view support request → switch to labelled staff prototype → review ticket and proposal → approve simulated action → return to customer request and inspect status.

Also review empty cart, no orders, invalid login, expired reset link, missing product, unavailable stock, failed message, forbidden staff route and failed action execution.
