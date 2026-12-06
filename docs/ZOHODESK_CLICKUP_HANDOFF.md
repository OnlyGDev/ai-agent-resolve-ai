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
