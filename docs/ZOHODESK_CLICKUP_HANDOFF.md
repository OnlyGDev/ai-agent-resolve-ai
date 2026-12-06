# Zoho Desk → ClickUp: ticket intake

This first phase is a one-way bridge. It picks up new tickets from the
configured Studio Shop Zoho Desk department, including tickets opened
directly in Zoho and tickets already sent there by the storefront. It
creates one internal ClickUp follow-up for each Zoho ticket ID. It does not
close tickets, send email, assign tasks, or make GitHub pull requests.

## Data and safeguards

Each task contains a generic Studio Shop support title, Zoho ticket number
or ID, and a validated Zoho link when the source supplies one. Customer
names, contact details, subject lines, summaries, transcripts, and order
data are not copied. Review the linked record in Zoho using the normal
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
