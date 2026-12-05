# Resolve AI for Studio Shop: Sentry monitoring plan

**Status: design only.** Sentry is not installed or connected. No credentials, event uploads, Slack access, GitHub App permissions, or ClickUp automations are needed to review this plan.

## What each tool does

| Signal or job | Tool | Example |
| --- | --- | --- |
| What happened in the running app | Sentry | An unexpected Django error when signing in, or a React checkout crash. |
| What a customer experienced | Resolve AI → Zoho Desk | “Login sends me back to the sign-in page.” This can happen even if no exception was thrown. |
| Decide, assign, and track a fix | ClickUp | An Engineering Bugs task records the symptom, expected behavior, and acceptance checks. |
| Check whether the code change works | GitHub CI and regression tests | Run frontend and backend tests on the PR and reproduce the flow after deployment. |
| Propose dependency upgrades | Dependabot and a maintainer | Propose Python or npm updates; review compatibility and CI before merging. |
| Notify maintainers, optionally | Slack | Receive selected issue alerts. Slack messages are not an input for the first version. |

Sentry collects events from **instrumented software while it runs**. It does not continuously read the repository or improve all the code. With the demo running only on the Mac, it will see failures from demo sessions when the SDK is enabled and can reach Sentry. No traffic means no application event to observe, and a quiet Sentry dashboard does not prove the app works. Use automated or manual test journeys for coverage. Optional code-aware tools such as Sentry Seer can be evaluated separately; no repo access or automatic fixes for the pilot.

## First milestone: crash reporting in the demo

1. Create separate Sentry projects for Django and React under a demo organization or workspace. Add each project’s DSN to its own app configuration; leave telemetry disabled by default. Use an explicit `local-demo` or `staging` environment and a release label tied to the build or commit. An API auth token is not needed to send SDK error events. If we later upload source maps through CI, use a separate restricted CI secret and keep it out of the browser and repository.
2. Start with unhandled errors only. Capture unexpected Django request/worker failures and React errors from the browser. Treat ordinary invalid passwords, validation errors, or user-initiated cancellations as expected behavior, not new bug alerts. Handle first-time and recurring failures differently so an outage does not create hundreds of tasks.
3. Send the minimum needed: environment, release, route template, component, error type, and scrubbed stack frames. Disable default PII, session replay, tracing, request bodies, and captured Python local variables for the pilot. Scrub the event and breadcrumbs before send and verify server-side scrubbing as a second layer. Never send names, email addresses, raw paths or query strings containing IDs, cookies, tokens, chat/ticket text, payment or order data, or screenshot attachments. Prefer an explicit allowlist and synthetic accounts. If we can't sanitize an event, drop it.
4. Trigger one clearly labeled synthetic exception per app in the demo or test harness, not through a public crash endpoint. Confirm grouping, environment, release, readable frames, and that no sensitive values arrived. Verify that a normal bad-password response does not create an alert.

## Second milestone: turn evidence into a bug draft

Start with a **manual triage** step. A recurring or high-impact Sentry issue can seed a draft for Engineering Bugs with the sanitized title, affected screen, release/environment, observed error, proposed reproduction to verify, and a link to the private Sentry issue. A single Sentry issue may relate to multiple customer cases. Store links in Django rather than copying customer records or raw Sentry payloads into ClickUp.

Example: a shopper reports “Login doesn’t work” in Zoho. A Django exception from the same flow and release is already in Sentry. A maintainer checks both and links them to one ClickUp bug. If the Sentry event is missing or unrelated, keep the customer report and investigate it anyway. If Sentry notices a crash first, draft an internal engineering bug without creating a customer-facing Zoho ticket.

Only automate once the demo works end to end. Use an authenticated event integration or scoped read-only polling, enqueue work, and deduplicate using the Sentry project and issue IDs. Repeated events update evidence rather than making duplicate tasks. Suppress the labeled smoke-test event from automated creation. Human review is required before a coding agent gets a task. Leave deployment, customer communication, and closure rules to the existing [engineering handoff plan](ENGINEERING_HANDOFF_PLAN.md). Sentry resolving an issue never closes a Zoho ticket by itself.

**Acceptance test:** repeated synthetic errors produce one candidate bug, normal login failures don't create noise, a matching support ticket can link to the same bug, and the customer case stays open until the fix is verified.

## References

- [Sentry Django SDK](https://docs.sentry.io/platforms/python/integrations/django/) and [Sentry React SDK](https://docs.sentry.io/platforms/javascript/guides/react/)
- [Sentry alert actions](https://docs.sentry.io/api/monitors/list-available-alert-actions/) and [Sentry Seer](https://docs.sentry.io/api/seer/)
- [GitHub Dependabot version updates](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-version-updates)
