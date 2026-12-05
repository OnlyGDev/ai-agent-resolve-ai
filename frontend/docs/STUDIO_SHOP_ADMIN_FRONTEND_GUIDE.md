# Studio Shop Admin Dashboard: frontend implementation guide

**Status:** design for review. **Phase 1 is frontend-only:** React screens, local synthetic data, role previews and UI tests. Do not change Django, add APIs or database migrations, wire an AI model, connect Zoho/ClickUp/Sentry, or deploy the admin preview. The customer storefront is unchanged.

## 1. What we're building

A Studio Shop–branded operations dashboard for staff, separate from the customer storefront and Django Admin. The dashboard works without AI: staff see the numbers and work queues they are allowed to see, filter them, and drill into relevant records. A future **Ask Resolve AI** panel will help answer questions and prepare approved actions. Give it a restrained “Preview · not connected” state in Phase 1 rather than pretending it can act.

**First demo:** Switch from Customer Service to Super Admin. The support view shows open tickets and overdue orders. The super-admin view also shows demo sales and cross-team metrics. Change the date range, open the relevant table, and demonstrate that a direct link to Finance is denied in the support view.

## 2. Pages and layout

Reserve **/staff** and **/staff/** subpages. Keep Django's existing **/admin/** untouched. Add a separate frontend shell; don't mount the customer support launcher in it. The final deployment will also need a server-side SPA fallback for direct /staff links; that is not app work for this phase.

| Screen | Phase 1 content |
| --- | --- |
| **Overview** | Role-specific KPI cards, a trend chart and a short work queue. Each KPI links to a matching filtered table. |
| **Orders** | Paginated synthetic orders with status, order reference, dates, fulfillment estimate and last update. Amounts appear only for roles allowed to see them. |
| **Support** | Ticket queue with pending, in-progress and closed sample rows; filters, timestamps and issue category. Details show a short sanitized case summary and related order reference where allowed. |
| **Marketing** | Aggregate product performance, funnel counts and campaign placeholders. Don't imply campaign attribution is available when it isn't. |
| **Engineering** | Sample incidents and tasks with service, environment, severity and status. No real logs, customer details or account links. |
| **Finance** | Super-admin-only demo sales trend and checkout totals. Hide margin, costs, payment settlements and refunds unless valid sample fields are included and clearly labeled. |
| **Team** | Super-admin-only team workload and resolution summaries. Scope to business activity; no private staff messages or individual rankings in the first demo. |
| **Ask Resolve AI** | A preview panel with role-specific example questions. No model calls, data exports or external actions. |

Keep the storefront's green and cream palette, but design for quick scanning: desktop sidebar, mobile drawer, clear active page, accessible date filter, readable tables and named status labels. Do not rely on color alone. Charts should have labels and a short text or table summary. Support keyboard navigation, visible focus, loading/empty/error/denied states, and usable layouts at phone and desktop widths.

## 3. Permission matrix

| Area | Super Admin | Customer Service | Marketing | Technical |
| --- | --- | --- | --- | --- |
| Overview | Business-wide operational and demo sales metrics | Support workload, ticket metrics and overdue orders | Aggregate product and funnel metrics; permitted gross demo sales totals | Incidents, releases and engineering workload |
| Order details | Yes | Scoped order lookup for support; minimum fields | No individual orders | No individual orders; sanitized incident references only |
| Support desk / Zoho | Cases and support metrics | Scoped case access | Aggregate support trends only if explicitly enabled; no case content | Sanitized issue summaries, if linked to an incident |
| Marketing | Full dashboard | No | Aggregate marketing dashboard | No |
| Engineering / ClickUp / Sentry | Engineering dashboard | Read-only status of a case-linked escalation, if enabled later | No | Engineering and sanitized incident views |
| Finance | Yes, scoped to the store | No | No finance page, margins, refunds or costs | No |
| Team metrics and access changes | Team metrics; access changes are a separate future admin action | No | No | No |
| Resolve AI | Tools permitted for this role; approvals still apply | Support tools only | Aggregate marketing tools only | Engineering tools only; no repository mutation in this phase |

**Deny by default.** Design against named capabilities rather than scattered role checks. Candidate capabilities: overview.view, orders.view_scoped, orders.amounts.view, support.cases.view, marketing.aggregate.view, engineering.incidents.view, finance.view, team.metrics.view, assistant.view. Keep ownership and field scope separate from broad page access. The app-level Super Admin is not automatically a Django superuser and shouldn't get unrestricted platform or infrastructure access.

**Preview is not authorization.** The frontend matrix controls rendering and the simulated route guard only. A demo role picker is allowed only in the explicitly marked local preview. No real data goes into a bundle, and a production build must exclude or fail closed on the preview. Later Django will supply the actor's effective permissions, scope queries, redact fields, authorize each tool call and recheck authority at action execution. Hidden nav, localStorage, prompt text and client's chosen role never count as authorization. Until that backend exists, don't advertise real staff login or deploy /staff as if it were protected.

## 4. Metrics and filters

- **Orders placed:** count distinct orders created during the selected range. Use one reporting timezone (default Africa/Lagos for the demo); start inclusive, end exclusive. Show the timezone and active range.
- **Overdue orders:** open, non-cancelled, non-delivered orders with an estimated delivery date earlier than the as-of time. Exclude missing estimates from overdue and label them “No estimate.” This is a current snapshot, not a count of new overdue orders within the date range.
- **Open tickets:** current Open + In progress count. Time-range charts should instead name what they count, e.g. tickets created or closed each day. If closed timestamps or historical status changes aren't available, don't imply historical backlog counts.
- **Average chat rating:** mean 1–5 score of rated conversations closed during the range; show the rated-chat count and use “No ratings yet” when empty. Exclude unrated chats closed via ticket.
- **Demo sales:** total of selected, non-cancelled simulated orders in a single labeled currency; display “Demo sales,” not cash collected. No mixed-currency totals or implied net revenue.
- **Future metrics:** median resolution time and response-time targets only once real timestamps exist. Don't create a real-looking chart from unavailable data.

Trend comparisons should say what period is compared and handle zero baselines without invented percentages. Clicking a card must carry its filter into the list. Empty data, unavailable data and denied data are distinct states.

## 5. Frontend structure and data contract

Follow the existing React/Vite project. A suggested location is frontend/src/staff/ with a shared StaffShell, navigation/capability map, pages, reusable metric and table components, and a demo data adapter. Follow existing project routing patterns and avoid adding a router or chart library unless the UI needs it. Load the staff shell only for staff routes; public pages don't need the staff preview bundle.

- Start with deterministic TypeScript-style data contracts or documented JS shapes; keep fixtures synthetic and clearly labeled. Include no real names, addresses, transcripts, private links, order identifiers or credentials. Keep the fixture clock fixed for reproducible tests.
- Give the UI a small adapter shaped like getViewer(), getOverview(filters), listOrders(filters), listTickets(filters), and listIncidents(filters). Keep permission checks and field filtering inside the mock service as well as the nav. Out-of-scope previews must return denied, not broad data that the UI merely hides.
- Define response states: loading, success, empty, denied and error. Switching preview roles must clear prior datasets, filters and open drawers. Real APIs later need server-side filtering, pagination, auth and per-actor caches; never send a superset for the frontend to hide.
- Use URL query parameters for non-sensitive filters where useful; don't put customer details in URLs. No external requests, API secrets, logins, fake PRs or real ticket creation in Phase 1.

### Future assistant separation

Plan two backend behavior guides later: **Staff Assistant** (shared tone, scoped to the staff member's capabilities) and **Super Admin Assistant** (cross-team and finance questions, with the same approval requirements). Don't bake tool lists, sensitive instructions or privileged data into frontend code. The same visual panel can be reused; the server must supply the effective allowed tools. Keep reads separate from mutations. Refunds, sending customer messages, changing roles, publishing or merging remain explicit approval actions and must be audited when implemented.

Role-appropriate sample questions:
- Customer Service: “Which open tickets relate to overdue orders?”
- Marketing: “Which products drove the most demo sales this week?”
- Technical: “Which demo incidents are still open?”
- Super Admin: “How did sales, fulfillment and support perform this week?”

## 6. Build order and acceptance checklist

1. **Shell and access preview:** staff route, sidebar, mobile drawer, permissions matrix, isolated role switch, and denied page. Check storefront routes remain unchanged.
2. **Dashboard:** role-aware overview, date filter, metric cards and one trend chart. Hand-verify fixture totals against metric definitions.
3. **Work queues:** Orders and Support first, then read-only Marketing, Engineering, Finance and Team views as needed. Add a non-connected assistant preview last.
4. **Verify before backend work:** run existing frontend test/lint/build commands and add targeted tests. Review the desktop and mobile layouts with the user.

- [ ] Customer Service navigating directly to Finance sees Access denied, not a sales figure, chart or stale super-admin response.
- [ ] Marketing cannot open order detail or chat transcripts; Technical doesn't receive finance totals or raw customer details.
- [ ] Switching from Super Admin clears data from the previous role; an unknown role grants nothing.
- [ ] Date boundaries, overdue definitions, empty periods and unrated conversations behave as specified.
- [ ] Card-to-table navigation, pagination, keyboard focus, and mobile navigation work. No external or real-data calls.
- [ ] /admin and storefront flows stay unchanged. Staging release excludes the demo role picker and does not expose a mock staff auth path.
- [ ] Guide and UI identify all fixtures as demo data. No Django, integration, model, credential or deployment changes in this milestone.

**First build target after sign-off:** Overview + Orders + Support with the four role views. Add deeper reporting and connected staff AI only after the frontend and permission experience are reviewed.

## Running the frontend preview

Run `npm run dev` in `frontend`, then open `http://localhost:5173/staff`.
This preview uses fictional business data and a demo role picker. It does not
authenticate staff, call an AI model, or connect to Django or any other service.
The production build excludes the preview and fixtures; Django still owns
`/admin/`. Keep real permissions on the server when introducing live data.

Run `npm test`, `npm run lint`, and `npm run build` from `frontend`.
The preview tests cover role-scoped fields, denied routes, filters, and KPI totals.

Ask Resolve AI opens as a wide right-hand drawer on desktop and fills the
viewport on phones. Close it with the close button or Escape; it remains a
preview and does not send messages.

Staff navigation and filters update in place. Direct links, reloads, and
browser Back and Forward resolve from the address bar; leaving the staff
workspace still follows normal browser navigation.

Both support panels close from a click or tap on the backdrop, where visible.
The animation respects reduced motion. Closing the panel is not ending a chat.
