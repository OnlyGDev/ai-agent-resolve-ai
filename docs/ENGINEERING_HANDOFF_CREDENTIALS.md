# Resolve AI engineering handoff: credentials checklist

These are **planned settings only**, not active integrations. Do not replace the current backend environment file with the example. When needed, add actual values only to the private `backend/.env` (or the deployed service's secret store). Never paste tokens or keys in chat, ClickUp, screenshots, or a Git commit. Existing OpenAI and Zoho credentials remain unchanged; for the engineering agent, use separate credentials only when that worker is introduced.

## First: ClickUp task creation

1. Create a dedicated **Resolve AI Demo** list in your own ClickUp workspace, not in a client workspace. Prefer a test/integration account with the smallest available workspace access. A personal token inherits the user's existing access; setting a List ID in Resolve AI doesn't narrow the token's permissions.
2. Using that account, go to **avatar → Settings → Apps → API Token → Generate**. Save it privately as `CLICKUP_API_TOKEN`. Use ClickUp OAuth instead if you later onboard other organizations.
3. Copy the demo list link. For links with a path ending in `/li/<id>`, the value after `/li/` is the List ID. If your view link is different, confirm the ID in ClickUp's List API; a view ID is not a List ID. Save the List ID as `CLICKUP_LIST_ID`.
4. Keep the integration disabled until the single synthetic task test is ready. `CLICKUP_WORKSPACE_ID` and `CLICKUP_WEBHOOK_SECRET` are only for the later status callback. ClickUp creates the signing secret during webhook registration; you don't generate that one yourself.

[ClickUp API token instructions](https://developer.clickup.com/docs/authentication) · [ClickUp webhook setup](https://developer.clickup.com/docs/webhooks)

## Later: GitHub draft pull requests

1. Set up the private Resolve AI repo, scan for secrets before any push, and make sure the repo can enforce protected-branch review and CI without a bot bypass. Until then, use local patches.
2. On GitHub, go to **Settings → Developer settings → GitHub Apps → New GitHub App**. Choose **Only on this account** and initially disable **Active** under Webhook. No personal access token, OAuth client secret, SSH deploy key, or webhook secret is needed for this stage.
3. For draft PRs, use repository permissions **Contents: Read and write** to push feature branches and **Pull requests: Read and write** to open draft PRs. Leave Administration, workflows and unrelated permissions off, and give the app no exception to the main-branch rules.
4. Open the app's settings. Copy **App ID** (not Client ID) to `GITHUB_APP_ID`. Under **Private keys**, select **Generate a private key**. Keep the downloaded PEM outside the project, readable only by your account or the worker, and put its absolute path in `GITHUB_APP_PRIVATE_KEY_PATH`.
5. Select **Install App**, select your account, and choose **Only select repositories → Resolve AI**. Save the **Installation ID** (`GITHUB_INSTALLATION_ID`), which GitHub can provide from the installation details or the official installation API. Set `GITHUB_REPO_OWNER` and `GITHUB_REPO_NAME` from the repo URL. The worker will generate short-lived installation tokens; don't manually store an installation token.
6. When we build the HTTPS webhook receiver, generate a unique strong signing secret for GitHub, put it in both the app's webhook settings and `GITHUB_WEBHOOK_SECRET`, and subscribe to pull request events. Keep it blank for now.

[Register a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app) · [Get the installation ID and authenticate](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation)

See the [engineering handoff plan](ENGINEERING_HANDOFF_PLAN.md) for rollout and review gates.
