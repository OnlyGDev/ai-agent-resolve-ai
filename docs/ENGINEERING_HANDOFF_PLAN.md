# Resolve AI: support-to-engineering plan

**Status: planned only.** This phase does not connect ClickUp or GitHub, create external records, grant permissions, or push code.

## Where we are now

Studio Shop has a customer-facing chat powered by OpenAI. It answers shop questions, checks the customer's own orders in Django, and can draft a support report. Only the customer submitting the reviewed report creates a support ticket. Django keeps the local reference, sends approved reports to Zoho Desk, and reads status changes back through the existing local worker. See [Live chat](../backend/docs/LIVE_CHAT.md), [Ticket handoff](../backend/docs/TICKET_HANDOFF.md), and [Zoho setup](../backend/docs/ZOHO_DESK_SETUP.md).

## Recommendation: GitHub for this demo

Use Git for version control and a private GitHub repository initially. Bitbucket is workable and already familiar, but GitHub gives this portfolio project a straightforward home for draft pull requests, repeatable CI checks, and a human-reviewed merge. Check that the chosen private-repository plan supports enforcing the intended branch rules before granting the bot write access. If enforcement isn't available, keep the first pilot local and submit patches manually. Never make the live demo repository public just to get branch protection. A separately scrubbed portfolio repo can come later.

- **Sentry (planned):** runtime crash evidence from the running demo. See the [monitoring plan](SENTRY_MONITORING_PLAN.md).
- **Zoho Desk:** customer case, support follow-up and customer-visible status.
- **ClickUp:** engineering intake, ownership, acceptance criteria and verification.
- **GitHub:** branch, diff, test results, review, merge and release evidence.
- **Django:** links the records and enforces transition rules. The support assistant and coding agent can share the Resolve AI name, but use separate credentials, access and responsibilities.

## Proposed workflow

1. **Submit and triage.** Django saves the reviewed ticket and the existing worker sends it to Zoho. If it describes a likely shop defect, create one task in a dedicated ClickUp demo list. Routine order status, refunds, returns, and general questions stay in Zoho unless staff explicitly escalates them. Route sensitive/security reports to staff only, outside the coding pipeline.
2. **Create a useful task.** Include the RA reference, sanitized title and summary, affected route or feature, expected vs. actual result, available reproduction details, and acceptance criteria. Keep the customer ID in Django; engineering can link by RA reference. Never send names, emails, addresses, raw chats, payment details, screenshots, or order records into the engineering pipeline. Don't use a real customer account as a test fixture.
3. **Approve implementation.** A maintainer triages and moves a task to **Ready for AI** only after checking its scope and sanitized requirements. The coding agent treats task text as untrusted input, works in an isolated checkout of the one approved repo, and can handle narrow non-security fixes with synthetic fixtures. It creates a patch, runs tests, and opens a **draft PR** from a dedicated branch. No production credentials, raw ticket access, admin perms, merging, deployments, or ticket closure. Attribute uncertainty and return unclear or risky changes to a person.
4. **Review and release.** A human reviews the diff and test results, then merges. GitHub reports the merge and ClickUp moves to **Merged / awaiting verification**, not Done. Once the fix is deployed to the environment the customer uses and verified, the maintainer marks ClickUp **Done / verified**. For the local portfolio demo, a documented check of the running demo build stands in for production verification.
5. **Close the support loop.** Only after all linked engineering tasks are Done / verified, with merge and release evidence for PR-based fixes, may the worker close the mapped Zoho case. Manual fixes may skip the PR only with explicit staff verification. Support can hold a case open for follow-up. Closing a ClickUp task prematurely or merging a PR alone must not close Zoho. The existing read-back then removes the closed case from Studio Shop's Open tickets. Reopening a case sends it back to triage without automatically reopening PRs or filing duplicate tasks.

## Build in small stages

1. **Repository baseline:** review ignores and scan for secrets, local databases, credentials, and test/customer data before the first push. Set up backend tests on isolated PostgreSQL and frontend tests, lint, and build in CI.
2. **One-way ClickUp demo:** add a sandbox list, a scoped integration, and a durable outbox. Start with one synthetic bug and verify that one ticket creates exactly one sanitized task. Persist linked IDs, stage, timestamps and safe error codes. Recover ambiguous creates by finding the existing task via RA reference, rather than creating another.
3. **Human-triggered draft PR:** connect a repository-scoped identity only after CI and review controls are in place. Test on a small UI defect. Share tests and acceptance criteria in the PR, not customer data.
4. **Return path:** verify signed GitHub and ClickUp events, acknowledge quickly, and process outside the webhook request. Deduplicate delivery IDs and re-read the authoritative records before moving stages or closing tickets. Reconcile missed events and retain a manual override. Keep Zoho closure disabled during the first dry run.
5. **Pilot end to end:** demo a synthetic issue from Studio Shop → Zoho → ClickUp → draft PR → human review → verified release → closed Zoho ticket → removal from the shop's Open tickets.

## Key checks before enabling automation

- Duplicate ticket submissions, retries, events, and late deliveries do not create a second task or PR.
- Support-only issues, labelling a task Done early, failed CI, unmerged PRs, and unreleased fixes do not cause automatic closure.
- Instructions embedded in tickets/ClickUp cannot authorize code changes, tool access, outbound messages, or changes to permissions.
- A reviewer can inspect an audit trail from local ticket to task, PR, verified release, and closure. Dry-run logs expose IDs/statuses, not customer payloads.
- A failed integration leaves the customer case intact. A manual review path exists for anything the automation can't classify or confirm.

References: [GitHub branch protection and plan availability](https://docs.github.com/en/rest/branches/branch-protection), [ClickUp task webhook events](https://developer.clickup.com/docs/webhooktaskpayloads), [Bitbucket pull request settings](https://support.atlassian.com/bitbucket-cloud/docs/pull-request-and-merge-settings/).
