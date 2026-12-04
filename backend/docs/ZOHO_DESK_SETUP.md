# Zoho Desk setup for Resolve AI

The integration uses a local ticket queue and a worker. Keep the sample environment disabled, and enable a real demo environment only after verifying its credentials and department.

## Pick the free product

Start with the **Free Edition** under [Zoho Desk pricing](https://www.zoho.com/desk/pricing.html). It is a different product from Zoho CRM (the sales app) and CRM Plus (the bundle). Zoho lists three agents and 5,000 base API credits for Desk Free; credits are not the same as number of tickets or calls. Use the default department in a separate demo portal if possible. No paid sandbox, live chat, CRM Plus, or OpenAI key is needed to prepare ticket sync. [API credit limits](https://help.zoho.com/portal/en/kb/desk/developer-space/apidashboard/articles/working-with-api-credits).

## Find your portal and department

1. Open your Zoho Desk portal. Under **Setup → Developer Space → API**, copy the organization ID into `ZOHO_DESK_ORG_ID`.
2. Under **Setup → Organization → Departments**, open the default demo department and copy its numeric ID from the department URL into `ZOHO_DESK_DEPARTMENT_ID`. If that screen is unavailable, a later read-only lookup can list departments with the appropriate settings-read permission. Do not use a real support department for test tickets.
3. Set `ZOHO_DESK_API_BASE_URL` to the Desk service's regional API root, not the portal's friendly path or the generic Zoho CRM API. For a US portal the example is `https://desk.zoho.com/api/v1`. Set `ZOHO_DESK_ACCOUNTS_URL` to the matching regional Accounts host; US example: `https://accounts.zoho.com`. Use the region your account actually shows, not an assumption based on where you live. [Desk API reference](https://desk.zoho.com/DeskAPIDocument).

## Get OAuth credentials for your demo

1. In your regional [Zoho API Console](https://api-console.zoho.com/), choose **Self Client** for your own demo portal. Under **Client Secret** copy the client ID and client secret into the matching fields in **`backend/.env` only**.
2. In **Generate Code**, use the narrow ticket scopes `Desk.tickets.CREATE,Desk.tickets.READ` for creating a case and verifying it. Pick the intended Zoho Desk portal if asked. The generated code is short-lived and is **not** the refresh token.
3. Follow [Zoho’s authorization code exchange](https://www.zoho.com/developer/oauth/self-client/authorization-code-flow.html#step-2) from your own computer. It is a POST to the regional Accounts host at `/oauth/v2/token` with `grant_type=authorization_code`, `client_id`, `client_secret`, and the generated `code`. Copy only the returned `refresh_token` into `ZOHO_DESK_REFRESH_TOKEN`. Don't store the short-lived access token in this file. Use a local client or secure prompt; don’t put secrets in chat, screenshots, source control, or CLI history.
4. Keep `backend/.env.example` blank. Once the values are in `backend/.env`, confirm only that the fields are filled. Check the portal, department and customer notification settings before any authorized test ticket. The configured local demo portal now has a verified synthetic ticket, Zoho #102, reference RA-827FFC73F4B64158; no contact email or real customer data was sent.

Self Client is for this local demo under your own Zoho account. A client-facing integration should use authorization appropriate for the client’s portal and user, not reuse your demo credentials.

## Run and recover sync

When `ZOHO_DESK_ENABLED=true` in the private environment, run the worker from `backend/`:

```sh
.venv/bin/python manage.py sync_zoho_tickets --watch
```

Only new, explicitly confirmed tickets with Zoho disclosure are queued. A reviewed summary, subject, local reference and limited contact details are sent. The worker never sends the whole chat, attachments, address, payment information, or OpenAI data. The demo fixture uses a reserved address which the integration deliberately does not send to Zoho.

Check Status and Zoho sync state in Django admin. A confirmed rejection stays local and requires an operator to fix the error before `--retry-failed LOCAL_TICKET_UUID`. An interrupted or ambiguous response is **not retried automatically**: search Zoho for the exact RA reference and use `--reconcile LOCAL_TICKET_UUID --remote-id ZOHO_TICKET_ID` after finding the matching case. It verifies the reference and department before saving the mapping. Do not re-post a ticket whose create outcome is unknown.

### Status from Zoho back to Studio Shop

In watch mode the worker also reads one linked ticket from Zoho roughly every 30 seconds, rotating through both open and closed tickets. Only the linked case in the configured department can update the local status. A closed ticket drops out of **Open tickets**; a reopened one reappears. Reopen the Tickets tab to reload the list. A failed read or unknown status leaves the last known state intact. The worker sends no status updates back to Zoho and leaves chat history untouched.

No Celery, Redis, webhook, new OAuth scope, or migration is required. Keep one worker running while the Mac is awake. More tickets take longer to cycle through; before production, consider signed Zoho webhooks with a reconciliation job, and use a managed worker.
