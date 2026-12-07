# Zoho Desk → ClickUp: ticket intake

This first phase is a one-way bridge. It picks up new tickets from the
configured Studio Shop Zoho Desk department, including tickets opened
directly in Zoho and tickets already sent there by the storefront. It
creates one internal ClickUp follow-up for each Zoho ticket ID. It does not
close tickets, send email, assign tasks, or make GitHub pull requests.

## Data and safeguards

Each task contains a generic Studio Shop support title, Zoho ticket number
or ID, and a validated Zoho link when the source supplies one. Customer
names, contact details, subject lines, summaries verbatim, transcripts, and order
data are not copied. For a matching reviewed storefront report, the task
also includes a short issue summary built from fixed issue, page, and symptom
labels. Tickets opened directly in Zoho remain link-only. Review the linked record in Zoho using the normal
department permissions. No defect classification or AI is needed for intake.

A database record tracks every linked ticket. Repeated polls and simultaneous
workers cannot claim a second task. If ClickUp timed out or the response
was lost, review the task in ClickUp using the stable ZD ticket marker before
taking any action. Do not retry a sending/uncertain row blindly. The bridge
does not advance discovery after an incomplete or invalid source scan. A
short overlap protects against ordinary source delays; monitor scan limits
and large outages rather than assuming the bridge caught up.

## Before any real rollout

1. Confirm the destination list with the owner. If all support tickets get
   tasks, prefer a dedicated Support Follow-ups list over Engineering Bugs.
2. Confirm the existing Zoho credentials can list the intended department
   and the ClickUp token is restricted to the intended workspace/list.
3. Apply the migration after verifying the target database. In the private
   environment, set CLICKUP_LIST_ID and CLICKUP_ZOHO_START_AT (an ISO timestamp
   with timezone for the approved first ticket time). Keep CLICKUP_ENABLED
   off until the destination, cutoff, and exact payload are approved.
4. For the first enablement, test one synthetic new ticket, repeat the poll,
   and verify one task and one linked row in Django Admin. The command is
   manage.py sync_clickup_tasks, or append --watch for the two-minute poll.
   No worker schedule is installed by this change. Test that the list has
   no unexpected assignment or notification automations before going live.

Customer notification and Zoho closure are a separate phase. Only a
verified resolution should trigger them, after the fix reaches customers.
GitHub automation remains paused.


## Private comment back to Zoho

After ClickUp confirms a new task, the bridge stores the task ID and then
adds an **Open the linked ClickUp task** private comment to that exact Zoho
ticket. The comment contains only the ClickUp URL. It is not a customer
reply, and the bridge never falls back to a public comment.

This requires `Desk.tickets.UPDATE` on the Zoho OAuth grant in addition to
the existing access. Apply migration `0004_clickup_private_zoho_note` before
running the bridge. In Django Admin, the ClickUp handoff shows the note
state, Zoho comment ID, and any error separately from task delivery.
Existing linked rows are not backfilled. If a note is rejected or its
result is unknown, verify the ticket in Zoho and add it privately there
if missing. The bridge does not retry the note or create another task.


## Local near-real-time storefront delivery

When `SUPPORT_TICKET_CELERY_ENABLED=true`, each newly submitted storefront
ticket with explicit Zoho consent publishes its UUID to a dedicated Redis
queue after PostgreSQL has committed. No report text, credentials, or
customer details go into Redis. The Celery worker processes that one ticket
through Zoho, creates the ClickUp task and adds the private Zoho link.
Zoho and ClickUp claims use existing database guards: delayed or duplicated
jobs do not replay uncertain writes. Direct Zoho tickets still arrive by
the existing department poller; no public webhook is installed.

Use local Redis on loopback only (the demo uses port 6382), then start the
worker from `backend/` with `uv run --no-sync celery -A config.celery:app worker
--pool=solo --concurrency=1 -Q resolve_ai_support -n resolve-ai-support@%h`.
Restart Django after enabling the environment switch. Verify the worker and
broker are ready before accepting requests. Existing queued tickets are not
backfilled. If publishing fails, the ticket stays queued in PostgreSQL;
inspect it and use `manage.py sync_zoho_tickets --ticket <reviewed UUID>`
for a targeted recovery. To pause the fast path set the flag to false,
reload Django, and stop the worker. Keep the private comment permission
and existing ClickUp start time/destination unchanged.


## ClickUp resolution email and closure (off by default)

The optional resolution worker checks linked tasks created on or after
`RESOLUTION_START_AT` and matches only the configured terminal status in
`CLICKUP_RESOLVED_STATUS`. Verify that this status is the one applied by
the intended ClickUp close checkbox. Only an exact task/list and Zoho
ticket/department match can proceed.

The worker sends one in-ticket reply to the verified customer from the
approved Zoho support address `ZOHO_RESOLUTION_FROM_EMAIL`. An optional
`RESOLUTION_ONLY_RECIPIENT` limits a staged trial to one approved inbox.
Set `RESOLUTION_ONLY_TASK_ID` as well to restrict a one-ticket test before
any webhook can enqueue other linked tasks.
Only after Zoho reports `SUCCESS` for the exact reply does it switch the
ticket to `ZOHO_RESOLUTION_CLOSED_STATUS`. Pending mail is checked again,
not resent. A failed or unknown result keeps the ticket open for review.
Do not use a second Zoho notification rule to send the same resolution
message. The workflow never reads or forwards ClickUp comments.

Review the message text and confirm the allowed sender and status names
before a live test. Use `manage.py sync_clickup_resolutions --task <id>`
for a scoped test and repeat after 30 seconds if the email is pending.
Continuous checks require a separately enabled `--watch` process and
`RESOLUTION_SYNC_ENABLED=true`. This is off by default and not enabled by
live ticket intake. No old tickets are backfilled.


### Real-time ClickUp webhook (off by default)

The local Django receiver is POST /api/webhooks/clickup/. For rollout,
deploy and allow only that exact HTTPS path in Nginx with a 64 KB body limit
and no storefront Origin requirement. The app returns 404 until the webhook
flag, ID and secret are configured. With resolution emails disabled, a
correctly signed event is acknowledged but never queued. It requires
ClickUp's signature over the raw body and the registered webhook ID.

After deploying the receiver, register one taskStatusUpdated webhook scoped
to Resolve AI Demo via ClickUp's Create Webhook API and save the returned
ID and secret privately. Confirm the selected checkbox status, approved
Zoho sender, one test recipient and a new-ticket cutoff. Enable the flags
only for the test, then close one linked demo task; verify one successful
resolution email before Zoho closure. Signed events queue only the task ID;
the worker rechecks current status and list and uses the recorded state to
avoid sending a second email on event replay. No webhook was registered as
part of this local change.


### Missing-delivery chat intake

When a signed-in shopper reports that an order has not arrived, the assistant
asks for the order reference unless a verified order is already attached. It
only checks orders from that shopper’s account, reports the recorded tracking
status, and offers a ticket draft for review. The shopper must submit the draft
before Zoho or ClickUp receives anything.


For missing-delivery reports, ClickUp includes the short reference only when
the ticket links to an order owned by the shopper. It never copies an order
reference typed into the chat or the full order ID. When deploying changes
to the summary logic, restart both the Celery worker and the Zoho-to-ClickUp
poller as well as the web process so all three use the same release.
