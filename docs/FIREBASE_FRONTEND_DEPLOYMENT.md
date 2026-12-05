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

These are **implementation steps**, not just Hosting settings. The current frontend uses relative paths, same-origin cookies, and a WebSocket on the frontend hostname.

1. Add a public build option such as `VITE_API_BASE_URL=https://api-resolveai.onlyg.dev`. Use it consistently for health, catalog, account, order, and support requests, and for relative product-image URLs. Derive the `wss:` origin for the support socket from that API base. Preserve the relative-path Vite proxy for local development. Never put keys or passwords in a [Vite build variable](https://vite.dev/guide/env-and-mode.html); the browser can see them.
2. For authenticated requests, including the CSRF bootstrap, send credentials using `credentials: 'include'` in the split build. Continue sending the JSON CSRF token as `X-CSRFToken` on writes. Configure Django to allow credentialed CORS **only** for `https://resolveai.onlyg.dev`, including required preflight headers and methods. Do not use a wildcard origin.
3. On the VPS, set `DJANGO_ALLOWED_HOSTS` for `api-resolveai.onlyg.dev` (and the loopback health check), and explicitly trust `https://resolveai.onlyg.dev` for both `DJANGO_CSRF_TRUSTED_ORIGINS` and `SUPPORT_WEBSOCKET_ORIGINS`. Verify Nginx forwards the WebSocket upgrade and overwrites the forwarded HTTPS header. Use secure cookies, keep session cookies scoped to the API host, and run Django’s deployment checks. The two HTTPS subdomains are same-site but not same-origin.
4. Do not include the unprotected staff preview in the public customer build. Keep Django admin private. Keep the existing Python/Django compatibility warning and PostgreSQL verification from the [VPS guide](VPS_SERVER_SETUP.md) as public launch gates.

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

The environment variable is a proposed name: this build command only changes the API origin after step 2 is implemented. Use the [preview channel](https://firebase.google.com/docs/hosting/test-preview-deploy) to inspect the static build. Preview links are shareable and the default Firebase domain is cross-site to `onlyg.dev`. Do not widen the production allowlist or weaken cookies to make that URL work. Test full authenticated flows on your HTTPS custom hostname or an explicitly allowed same-site staging hostname.

Before live release, verify catalog and product images, sign-in and sign-out across refresh, a CSRF-protected write, order isolation between two synthetic users, and live chat over WSS. Confirm the production API rejects an unapproved origin. If using Zoho, verify one synthetic ticket end-to-end before enabling it for general use.

Once verified, confirm the CLI target still points at **Resolve AI**, then explicitly publish:

```bash
firebase deploy --only hosting --project "$FIREBASE_PROJECT_ID"
```

Recheck the custom hostname after release. If a frontend rollout needs reverting, use Firebase Hosting’s release history; VPS or database rollback is a separate change.
