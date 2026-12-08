# Resolve AI VPS server setup

This runbook covers the Studio Shop customer demo on Hostinger. It is not a record of a live deployment.

## 1. Provision and prepare Ubuntu from scratch

| Item | Status |
| --- | --- |
| Hostinger VPS | Ubuntu 26.04.1 LTS (x86_64), verified over SSH |
| OS updates | 54 updates applied at setup; no reboot was required at that check |
| Daily SSH login | `ubuntu`, verified with the existing Mac SSH key after the updates |
| Project folder | `/home/ubuntu/projects/resolve-ai`, owned by `ubuntu` |
| Base tools | Git, curl, and CA certificates verified |
| Backend runtime | Staging environment uses uv-managed Python 3.15.2; Python 3.12.16 is retained for rollback |
| Root access | Left unchanged; use only for system administration |
| Repository on the server | Updates reported pushed by the owner; verify the VPS checkout below |
| App services, database, DNS, HTTPS and monitoring | Not verified by this runbook |

For a new server, choose plain Ubuntu LTS and add your Mac's **public** SSH key in Hostinger. Keep an existing root session or the provider console open while creating and testing the non-root account. On a fresh VPS as root:

```bash
apt-get update
apt-get upgrade
apt-get install git curl ca-certificates postgresql nginx supervisor
adduser --disabled-password --gecos '' ubuntu
install -d -m 700 -o ubuntu -g ubuntu /home/ubuntu/.ssh
install -d -m 750 -o ubuntu -g ubuntu /home/ubuntu/projects /home/ubuntu/projects/resolve-ai
```

Skip user creation if the account already exists. Add only your own verified public key to `/home/ubuntu/.ssh/authorized_keys`, owned by `ubuntu:ubuntu` with mode `600`. Never overwrite existing authorized keys or copy a private key. Test the new login in a second Mac terminal before changing any admin SSH policy. On a fresh VPS, this procedure does not grant `ubuntu` sudo. Perform package and service administration from the separate admin session until you've deliberately chosen the operator policy below.

From your Mac, open the VPS with `ssh ubuntu@<VPS_PUBLIC_IP>`. Within the connection:

```bash
whoami
cd ~/projects/resolve-ai
git status --short --branch
git log -1 --oneline
```

If the repository is already there, do not clone again. A GitHub push alone does not update or restart the VPS. Compare its checked-out commit with the commit you intend to deploy.

## 2. Private GitHub repository

The Mac-to-VPS key you use to log in is separate from the VPS-to-GitHub key. If the folder is empty and needs cloning, generate a dedicated SSH key **on the VPS as ubuntu**. Add its public `.pub` file in **Onlynfk/ai-agent-resolve-ai → Settings → Deploy keys**. Leave **Allow write access** unchecked. Do not copy your Mac private key or the GitHub App PEM to the VPS for cloning. The GitHub App is a separate integration.

```bash
cd ~/projects/resolve-ai
git clone -c core.sshCommand='ssh -i ~/.ssh/resolve-ai-deploy -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes' \
  git@github.com:Onlynfk/ai-agent-resolve-ai.git .
```

This assumes the key is named `~/.ssh/resolve-ai-deploy` and GitHub's host key was already verified and saved. See [GitHub's deploy key guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) and [SSH fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints).

## 3. Database, Python backend, and React build

**As the system administrator:** confirm PostgreSQL is active and listening only on loopback. Create a dedicated, non-superuser database role and a database it owns. If they already exist, inspect them instead of recreating them. Set the password interactively, not in shell history.

```bash
runuser -u postgres -- createuser --pwprompt resolve_ai
runuser -u postgres -- createdb --owner=resolve_ai resolve_ai
```

Plan backups and verify restoring to a separate database. Do not copy the Mac database or expose port 5432.

**As ubuntu:** install [uv](https://docs.astral.sh/uv/getting-started/installation/) from Astral. For a new account:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.12
cd ~/projects/resolve-ai/backend
uv venv --managed-python --python 3.12 .venv
uv pip sync --python .venv/bin/python requirements/prod.txt
```

These are the supported public-launch defaults. The current VPS checkout uses 3.15.2 as a staging experiment: all pinned packages installed, Django checks passed, and 85 of 87 backend tests passed with SQLite (two PostgreSQL-only tests skipped). [Django 5.2 does not list Python 3.15 as supported](https://docs.djangoproject.com/en/6.1/faq/install/#what-python-version-can-i-use-with-django). Before public launch, use the supported 3.12 environment or upgrade Django to a release that officially supports 3.15 and rerun the full suite against PostgreSQL. A 3.12.16 rollback environment is retained under `~/.local/state/resolve-ai/`; venvs are not relocatable for normal use, so restore it to `backend/.venv` before starting any service.

Create `backend/.env` privately (mode `600`), using `.env.example` for variable names only. Set `DJANGO_DEBUG=False`, a fresh `DJANGO_SECRET_KEY`, and `DATABASE_URL` for the dedicated PostgreSQL database. Include `127.0.0.1` in `DJANGO_ALLOWED_HOSTS` for private testing. Leave OpenAI and Zoho disabled until intentionally configured. Never commit the environment file.

Confirm the database target first, then run:

```bash
.venv/bin/python manage.py check --deploy
.venv/bin/python manage.py migrate --plan
.venv/bin/python manage.py migrate
.venv/bin/python manage.py collectstatic --noinput
```

Treat deployment warnings as follow-up work before public release. The existing catalog seed requires a local development database and debug mode; prepare a separate, synthetic import for the hosted demo rather than bypassing the guard.

**Frontend:** install [nvm](https://github.com/nvm-sh/nvm) for `ubuntu` and open a fresh shell. From the repository root, `.nvmrc` selects the Node version. React is installed from the lockfile, not globally:

```bash
cd ~/projects/resolve-ai
nvm install
nvm use
cd frontend
npm ci
npm run build
```

Build output is `frontend/dist/`; Django assets are in `backend/staticfiles/`. Publish only those assets to dedicated directories readable by Nginx. Keep the staff preview out of the customer release or put it behind real authentication. The Vite development server is not a deployment service.

## 4. Run the processes with Supervisor

Use [Supervisor](https://supervisord.org/configuration.html) for Resolve AI. Do not also start the same app command through a separate systemd unit. Nginx and PostgreSQL still use their Ubuntu system services. One Uvicorn ASGI process on loopback handles both HTTP and WebSocket traffic; the separate local development ports are not needed on the VPS.

As the administrator, put this in `/etc/supervisor/conf.d/resolve-ai.conf`:

```ini
[program:resolve-ai-web]
directory=/home/ubuntu/projects/resolve-ai/backend
command=/home/ubuntu/projects/resolve-ai/backend/.venv/bin/python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --ws-max-size 4096
user=ubuntu
environment=HOME="/home/ubuntu",USER="ubuntu"
autostart=true
autorestart=unexpected
stopasgroup=true
killasgroup=true

[program:resolve-ai-zoho]
directory=/home/ubuntu/projects/resolve-ai/backend
command=/home/ubuntu/projects/resolve-ai/backend/.venv/bin/python manage.py sync_zoho_tickets --watch
user=ubuntu
environment=HOME="/home/ubuntu",USER="ubuntu"
autostart=false
autorestart=unexpected
stopasgroup=true
killasgroup=true
```

```bash
systemctl enable --now supervisor
supervisorctl reread
supervisorctl update
supervisorctl status
curl -fsS http://127.0.0.1:8000/api/health/
```

For the Zoho worker, follow [Zoho Desk setup](../backend/docs/ZOHO_DESK_SETUP.md). Once enabled and verified, set its `autostart` to `true` and run `supervisorctl reread` and `supervisorctl update` so it starts after reboot. Diagnose locally with `supervisorctl tail resolve-ai-web stderr` or the worker's equivalent, without sharing credentials or customer data.

**No Celery or Redis for this milestone.** The current Zoho queue is stored in PostgreSQL and processed by the watcher. The WebSocket code uses database polling. Consider a shared channel layer, broker, or additional workers only when the app is changed to use them and there is a tested reason to add them.

## Private Django Admin through SSH

On the Resolve AI VPS, Supervisor manages `resolve-ai-web` on `127.0.0.1:8000`. Nginx serves the private admin, API, WebSocket route, and collected static assets on `127.0.0.1:8080`; neither port is public. The Nginx site is `/etc/nginx/sites-available/resolve-ai-private`. The loopback admin login, admin stylesheet, and API liveness checks passed. A public backend domain and TLS, Zoho worker activation, and deployment automation are separate changes.

From your Mac, leave this tunnel open:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:8080 ubuntu@<VPS_PUBLIC_IP>
```

Open `http://127.0.0.1:18080/admin/` in your Mac browser. If an admin account is needed, open a separate SSH login as `ubuntu`, go to `~/projects/resolve-ai/backend`, and use `.venv/bin/python manage.py createsuperuser`. Enter the password interactively. A system administrator can use `supervisorctl restart resolve-ai-web` and then check `supervisorctl status resolve-ai-web` and `curl -fsS http://127.0.0.1:8080/api/health/`.

**Ubuntu operator commands.** The owner explicitly enabled full passwordless sudo for `ubuntu` on this VPS. Treat that account's SSH key as root-level access. This is not the default for a new install, and no deployment workflow should use this admin access.

```bash
sudo supervisorctl status resolve-ai-web
sudo supervisorctl restart resolve-ai-web
```

To revoke full sudo and restore the earlier two-command scope, keep a separate root session open, remove only `/etc/sudoers.d/resolve-ai-ubuntu-admin`, and run `visudo -c`. The earlier scoped Supervisor rule remains installed.

After an intentional static-asset update, run `collectstatic` as `ubuntu`, then publish only those collected assets to `/var/www/resolve-ai-backend/static/` as the administrator. Do not make the app directory or environment file readable by Nginx.

## 5. Handoff to the domain guide

Verify the private health endpoint and database-backed catalog, and record the release commit. Then use [Domain and HTTPS setup](DOMAIN_AND_HTTPS_SETUP.md) for the public hostname, Nginx routing, and Let's Encrypt. Keep [Sentry](SENTRY_MONITORING_PLAN.md) optional and test with a synthetic event. Before upgrades, take a tested backup and check migration compatibility before rolling back an app release.


## Celery on the VPS

Run Redis through Ubuntu's `redis-server` service, bound only to loopback.
Use `redis://127.0.0.1:6379/8` for the dedicated Resolve AI support queue.
Never open Redis or PostgreSQL to the public internet.

Supervisor should run a separate `resolve-ai-celery` program, as `ubuntu`,
from `/home/ubuntu/projects/resolve-ai/backend`:

```sh
.venv/bin/python -m celery -A config.celery:app worker --pool=solo \\
  --concurrency=1 -Q resolve_ai_support -n resolve-ai-support@%h
```

Set `SUPPORT_TICKET_CELERY_ENABLED=true` and `CELERY_BROKER_URL` in the
private VPS environment. Keep `ZOHO_DESK_ENABLED` and `CLICKUP_ENABLED`
at their separately approved settings; installing the queue does not
authorize live external routing, replay old records, or install a webhook.
Apply the migration and collect static files before restarting the web
service. Verify Redis PING, Supervisor status, the worker's Celery ping,
and the public HTTPS health route. Back up the database before migrating.

## Guest support proxy

On the public API host, allow only the following guest-chat routes from the live storefront origin (`https://resolveai.onlyg.dev`). Preserve the existing 12 KB request limit and chat rate limits, and proxy these paths to the same loopback Django service. Django still enforces CSRF and session ownership.

| Public path | Methods |
| --- | --- |
| `/api/support/guest/conversations/` | GET, POST, OPTIONS |
| `/api/support/guest/conversations/<uuid>/` | GET, OPTIONS |
| `/api/support/guest/conversations/<uuid>/messages/` | POST, OPTIONS |
| `/api/support/guest/conversations/<uuid>/ticket/` | GET, POST, OPTIONS |

Keep the rest of the public allowlist and private admin routing unchanged. Apply migrations before making the public routes available. Run `nginx -t` before reloading. See [Guest customer chat](SUPPORT_ASSISTANT_GUIDE.md#guest-customer-chat) for the kill switch, data retention, and smoke tests.
