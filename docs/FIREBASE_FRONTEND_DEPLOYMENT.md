# Deploy the Resolve AI frontend to Firebase Hosting

**Chosen architecture:** Firebase Hosting for the React customer frontend; Hostinger VPS for Django, PostgreSQL, and optional background workers. A Firebase project for Resolve AI is separate from the existing OnlyG portfolio. No app is deployed by this guide.

| Component | Public address | Owner |
| --- | --- | --- |
| React app | `https://resolveai.onlyg.dev` | Firebase Hosting |
| Django API and product images | `https://api-resolveai.onlyg.dev` | VPS Nginx → Django / collected static assets |
| Live support socket | `wss://api-resolveai.onlyg.dev/ws/support/…` | VPS Nginx → Django ASGI |
| Database | No public address | VPS loopback only |

## 1. Create a separate Firebase project

In the [Firebase console](https://console.firebase.google.com/), create a project named **Resolve AI** and open **Hosting**. Note the exact project ID Firebase assigns. It might not match the display name. Don't select the portfolio's project or Hosting site. Hosting static assets does not require enabling Firebase Auth or Firestore; Django continues to handle accounts and data.

Install and sign in to the [Firebase CLI](https://firebase.google.com/docs/hosting/quickstart) on your Mac. In the Resolve AI checkout:

```bash
nvm use
cd frontend
firebase login
firebase projects:list
FIREBASE_PROJECT_ID='replace-with-your-resolve-ai-project-id'
firebase init hosting --project "$FIREBASE_PROJECT_ID"
```

Choose **dist** as the public directory, **yes** to single-page app routing and **no** to generating GitHub workflows from the CLI; this repo already provides its own preview workflow. Keep the checked-in Hosting config if the CLI asks to overwrite it. Don't overwrite the app entry point or another site's config. Verify the selected Hosting site before any deployment:

```bash
firebase hosting:sites:list --project "$FIREBASE_PROJECT_ID"
```

The Hosting config should publish only `dist` and redirect client-side routes internally to `/index.html`. Do not publish the repository root, backend source, or environment files. Do not add an `/api/**` SPA fallback and expect Django to run on Firebase; [Hosting's backend rewrite targets](https://firebase.google.com/docs/hosting/full-config#rewrites) are not a direct proxy to this VPS.

## 2. Prepare the frontend and backend for separate origins

The split-origin code is implemented in the integration changes. It is not yet running on the VPS or baked into the public Firebase release. By default, React points to `https://api-resolveai.onlyg.dev`, even with no frontend env file. For local development, copy `frontend/.env.example` to `frontend/.env.development.local` and restart Vite. Its `VITE_API_BASE_URL=local` setting uses the existing Vite proxy for API and WebSocket requests. The live Actions workflow can override the default through the optional **repository variable** `RESOLVE_AI_LIVE_API_BASE_URL`. Frontend values are embedded in the build. Never put private credentials there.

On the VPS, sync the backend's pinned production dependencies and update the **private** backend environment:

```dotenv
DJANGO_CORS_ALLOWED_ORIGINS=https://resolveai.onlyg.dev
DJANGO_CSRF_TRUSTED_ORIGINS=https://resolveai.onlyg.dev
SUPPORT_WEBSOCKET_ORIGINS=https://resolveai.onlyg.dev
DJANGO_TRUST_PROXY_HTTPS=True
```

Set the proxy flag only when Nginx is trusted and overwrites `X-Forwarded-Proto`; keep Django on loopback. Keep `DJANGO_ALLOWED_HOSTS` set for the API hostname and private health check. The backend defaults to secure cookies with debug off, and session cookies stay scoped to the API hostname. The two HTTPS subdomains are same-site but not same-origin. Credentialed CORS is restricted to the exact configured origin and to `/api/`; admin gets no CORS headers. Checkout permits the idempotency header, and writes continue to require a CSRF token.

After tests on PostgreSQL, enable the required customer API, product assets and WebSocket routes in Nginx while leaving admin separate. Keep the staff preview out of the public build and put usage limits in place before enabling billable AI or external ticket sync for public traffic. Do not widen the credentialed origin to the default Firebase preview on a different site to work around cookie restrictions.

Verified locally: the Django suite (90 tests on PostgreSQL, including allowed and rejected origins, checkout preflight and CSRF login), frontend suite (including live-default and local override tests), lint, and the Vite build with the HTTPS API origin. Browser sign-in and WSS on the real custom domain still need verification. Check the [VPS guide](VPS_SERVER_SETUP.md) for the currently staged Python version and support caveat.

## 3. Configure DNS and certificates

- **Frontend:** Add `resolveai.onlyg.dev` as a custom domain in Firebase Hosting. Enter the exact DNS records the Firebase wizard provides and wait for verification and its managed certificate. Do not point this hostname at the VPS. See [Firebase custom domains](https://firebase.google.com/docs/hosting/custom-domain).
- **Backend:** At the same DNS provider, add an A record for `api-resolveai` to the VPS public IPv4. Configure the Nginx site and Let’s Encrypt for **api-resolveai.onlyg.dev**, not the frontend. Use the split-host instructions at the top of the [Domain and HTTPS guide](DOMAIN_AND_HTTPS_SETUP.md).
- Leave the apex portfolio, mail records, and all unrelated subdomains untouched.

## 4. Connect GitHub Actions (preview only)

The repository's `.github/workflows/firebase-hosting.yml` builds, tests, and lints when `frontend/**`, `.nvmrc`, or the workflow changes. Backend-only changes do not trigger it. The workflow does not deploy to the live channel.

1. In the GitHub repo’s **Settings → Secrets and variables → Actions → Variables**, set `RESOLVE_AI_FIREBASE_PROJECT_ID` and `RESOLVE_AI_FIREBASE_SITE_ID` to the verified new Resolve AI target. The site ID may match the project ID; verify with `firebase hosting:sites:list`.
2. Create a GitHub environment named `firebase-preview`. Restrict deployment approval to a trusted maintainer where available. Store the Firebase Hosting deployment credential as the environment secret `FIREBASE_PREVIEW_SERVICE_ACCOUNT` for the specific Resolve AI project only, following [Firebase's GitHub integration](https://firebase.google.com/docs/hosting/github-integration). Do not commit the JSON, paste it in chat, or use a portfolio credential.
3. Leave `RESOLVE_AI_FIREBASE_PREVIEWS` unset until the customer-only build is ready for a shareable preview. Then set it to `true`. Optionally set `RESOLVE_AI_PREVIEW_API_BASE_URL` for the frontend's public build setting once that code exists. A same-repo pull request can then get a seven-day preview after checks pass. Forked pull requests run checks only; they are not given deployment credentials.
4. Check the workflow run in GitHub Actions for the preview link. Opening or merging a pull request does not publish to the live site. A later live workflow should use a separate protected environment and must wait for the HTTPS, cookies, and WebSocket smoke tests.

## 5. GitHub Actions live release

The separate `.github/workflows/firebase-hosting-live.yml` publishes only to the Resolve AI live Hosting site at `https://resolveai-4cb8b.web.app/`, never to the portfolio. It runs only from `main` in `OnlyGDev/ai-agent-resolve-ai`, and only once the live switch and both exact Firebase target IDs are set. PRs cannot initiate this job.

1. Create the GitHub environment `firebase-live` and add the dedicated Resolve AI JSON deployment credential as the environment secret `FIREBASE_LIVE_SERVICE_ACCOUNT`. Configure an approval or restrict its branch where available.
2. Keep `RESOLVE_AI_FIREBASE_LIVE` unset until deliberately publishing. To enable, set the repo variable `RESOLVE_AI_FIREBASE_LIVE=true`. Verify the existing two target IDs both equal `resolveai-4cb8b`.
3. Merge the live workflow into `main`. If it is already merged, select **Firebase frontend live → Run workflow** on `main`. Verify both jobs succeed and open the default HTTPS Hosting URL. Thereafter, a push or merge changing frontend paths can publish automatically after checks pass. Backend-only changes do not trigger it.
4. Until the split-origin implementation and HTTPS API are ready, the live release is a frontend-only deployment test: the API-backed catalog, accounts, and live chat will not work. Do not market it as a working hosted store yet. The production build excludes the staff dashboard. Turn off the switch to stop future automated publishing without removing the last release.

## 6. Manual preview and live release

From `frontend/`, after the code and configuration above are in place:

```bash
npm ci
npm test
npm run lint
VITE_API_BASE_URL=https://api-resolveai.onlyg.dev npm run build
firebase hosting:channel:deploy preview --project "$FIREBASE_PROJECT_ID" --expires 7d
```

Set the build variable before building; setting it after deployment does not change files already on Firebase. Use the [preview channel](https://firebase.google.com/docs/hosting/test-preview-deploy) to inspect the static build. Preview links are shareable and the default Firebase domain is cross-site to `onlyg.dev`. Do not widen the production allowlist or weaken cookies to make that URL work. Test full authenticated flows on your HTTPS custom hostname or an explicitly allowed same-site staging hostname.

Before live release, verify catalog and product images, sign-in and sign-out across refresh, a CSRF-protected write, order isolation between two synthetic users, and live chat over WSS. Confirm the production API rejects an unapproved origin. If using Zoho, verify one synthetic ticket end-to-end before enabling it for general use.

Once verified, confirm the CLI target still points at **Resolve AI**, then explicitly publish:

```bash
firebase deploy --only hosting --project "$FIREBASE_PROJECT_ID"
```

Recheck the custom hostname after release. If a frontend rollout needs reverting, use Firebase Hosting’s release history; VPS or database rollback is a separate change.

### Public demo catalog

The default Firebase URL and the custom storefront domain can browse the VPS
catalog without signing in. Nginx serves only GET/HEAD for the public product
and category lists and demo catalog illustrations, and allows cross-origin
catalog reads from those two storefront origins without credentials. This
catalog rollout does not open customer account, checkout, or chat routes.

The demo products live in PostgreSQL. The homepage loads all pages of the
featured product list, preserving filters, rather than assuming a single
25-row response.

Guests see that a Studio Shop account is required for live support. **Sign in
to chat** links to the supported storefront login; **Try a sample chat** stays
separate and doesn't save a conversation. On the default Firebase URLs, the
support panel doesn't request live conversations from the API.

The storefront header shows **Sign in** to guests and **My account** when the
customer session is active. On the Firebase fallback hosts, it links to the
custom storefront login without calling the session endpoint.

### Bag price lookups

The storefront and bag read product data without session cookies, including
when a bag lookup filters by multiple product slugs. Account and checkout
requests keep their separate authenticated request handling. The production
proxy can temporarily support older bag bundles on allowed origins only for
product slug queries; it strips cookies and authorization before forwarding
those public reads. Remove that compatibility rule after the new bundle is
live.


The support composer clears and echoes a submitted message locally while
waiting for Django. The signed-in conversation snapshot includes the
request’s client message ID so live updates replace, rather than duplicate,
the temporary bubble. On a send failure the draft is restored unless the
shopper has already started typing a new message, and the same client
message ID can be reused to retry.


Resuming a support chat reads the transcript over HTTP independently of the
notification socket. Socket notices queue at most one newer read without
interrupting the first. If the transcript fails to load, retry from inside
the support panel; the rest of the storefront does not need a reload.


The signed-in support panel prefetches its CSRF token and reuses it in memory
for up to five minutes, avoiding a separate token request on each message.
Django still validates the cookie and CSRF header on every write. The panel
drops its token on close or authentication rejection and does not auto-replay
a rejected write.
