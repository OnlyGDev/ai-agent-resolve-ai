# Resolve AI backend

Django 5.2 + Django REST Framework. Today the backend has the Django admin, session-authenticated API defaults, and a public `GET /api/health/` endpoint. Studio Shop reads the live local catalog from PostgreSQL through Django’s public read-only product and category lists. The email-based `accounts.User` model is implemented and migrated in PostgreSQL. The category, product and variant models are also implemented. Simulated orders, order history and tracking are implemented. Support records remain planned.

## Run the current backend

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. On macOS with Homebrew, use `brew install uv`. From the project root:

```sh
cd backend
uv venv --python 3.11 .venv  # First setup only
uv pip sync --python .venv/bin/python requirements/local.txt
source .venv/bin/activate
cp -n .env.example .env  # Keep an existing .env
```

Set a local-only `DJANGO_SECRET_KEY` in `.env`; verify the target database before running migrations. Set `DATABASE_URL` to a dedicated local PostgreSQL database. Do not migrate the preserved SQLite bootstrap database with the new user model. On a fresh PostgreSQL database, run:

```sh
python manage.py check
python manage.py showmigrations
python manage.py migrate --plan
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

In another terminal, run `curl -fsS http://127.0.0.1:8000/api/health/`. Expect `{"status":"ok","service":"resolve-ai-api"}`; this is liveness, not a database-readiness check. Admin is at `/admin/`. Use `python manage.py createsuperuser` only when you want to create a local admin.

| Setting | Local use |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required; local-only random secret. Never commit it. |
| `DJANGO_DEBUG` | Enable only for local development. |
| `DJANGO_ALLOWED_HOSTS` | Keep to the local hosts for development. |
| `DATABASE_URL` | Set to the dedicated PostgreSQL development database; keep credentials in `.env`. |

The Vite dev server proxies API calls to Django; keep both on one origin in the browser when testing sessions and CSRF. No provider keys, vector extension or task queue are needed to run the current backend.

## Dependency files

From `backend/`, sync the local environment with its pinned dependency profile:

| Profile | Command | Contents |
| --- | --- | --- |
| Local | `uv pip sync --python .venv/bin/python requirements/local.txt` | Includes production pins. Put future developer-only tools here. |
| Production | `python -m pip install -r requirements/prod.txt` | Pinned runtime dependencies only. |

An existing local `.venv` can also be synced with the local command without recreating it. This setup uses uv with the existing requirements files; it does not require a separate lockfile. The production profile remains unchanged. No new packages were added. Choose and configure a production WSGI/ASGI server separately; Django's development server is not a production server. `requirements.in` lists the direct runtime dependencies for maintaining the production pins.

## Local PostgreSQL status

A dedicated database, `resolve_ai_dev`, exists on the development Mac at `127.0.0.1:5432`. It was verified empty on December 4, 2026. Its dedicated owner role, also named `resolve_ai_dev`, is not a superuser and has no login yet. Public connection access was revoked for this database only. Django now connects to `resolve_ai_dev` using the locally supplied credentials. The old SQLite file was verified unchanged.

A local database administrator can verify the database with:

```sh
psql -h 127.0.0.1 -p 5432 -d resolve_ai_dev -c 'SELECT current_database();'
```

On December 4, 2026, Django applied `accounts.0001_initial` and the built-in migrations to the new PostgreSQL database. Verified no pending migrations, the presence of `accounts_user`, and a rolled-back database smoke test for email authentication and case-insensitive uniqueness. No user accounts or business data were seeded.

## Studio Shop demo catalog

With `DATABASE_URL` pointed at the local `resolve_ai_dev` PostgreSQL database and `DJANGO_DEBUG=True`, run:

```sh
python manage.py migrate
python manage.py seed_studio_shop
python manage.py runserver 127.0.0.1:8000
```

The seed command is restricted to the local demo database. It creates three categories and four synthetic products on the first run, and does not overwrite stored rows on later runs. The `catalog.0001_initial` migration creates Category, Product and ProductVariant. The product rows store same-origin image paths; the original artwork is served from `catalog/static/catalog/`, not stored as database blobs. No CDN or upload account is required.

Verify with `curl -fsS 'http://localhost:5173/api/products/?featured=true'` and `curl -fsS http://localhost:5173/api/categories/` while Vite is running. Both responses are paginated and contain public catalog information only. `GET /api/products/` includes the default variant’s price in cents, currency and availability, not its stock count. Inactive records are excluded. The homepage uses the featured page and applies search and category filtering locally. Orders, checkout and customer accounts are not exposed by these endpoints.

Eight backend tests, an idempotent PostgreSQL seed run, frontend lint/build and Chrome smoke checks passed. The browser loaded all four illustrations from their API-provided URLs. Production deploys should collect and serve the SVG assets under the same static URL paths.

## Customer accounts and profiles

The customer session routes and protected profile GET/PATCH are live locally. Apply `accounts.0002_customerprofile` with the usual migrations. See the [customer accounts guide](../frontend/docs/CUSTOMER_ACCOUNTS.md) for endpoints, the browser flow, test results and production limitations. Vite origins are trusted by default only in debug; use `DJANGO_CSRF_TRUSTED_ORIGINS` explicitly for a deployment that needs multiple trusted origins.

## Demo checkout

Migration `orders.0001_initial` adds orders and item snapshots. The authenticated checkout endpoint validates owned addresses, recomputes price totals and adjusts demo stock atomically. See the [checkout milestone](../frontend/docs/DEMO_CHECKOUT.md) for routes, retry behavior and verification.

## Demo tracking

The shipping migrations add an initial event and estimate to placed demo orders. API reads are owner-only, and the delayed example is local-only. See the [tracking milestone](../frontend/docs/ORDER_TRACKING.md) for the data, endpoints and verification.

## Resolve AI chat (design draft)

See the [backend chat implementation guide](docs/CHAT_BACKEND_GUIDE.md) for conversations, messages, and OpenAI setup. The Django chat and ticket models are in place. For signed-in chat, see the [live chat implementation, settings, and WebSocket run notes](docs/LIVE_CHAT.md). Review the [Studio Shop assistant knowledge and behavior draft](support_chat/knowledge/STUDIO_SHOP_ASSISTANT.md) before enabling model replies.

## Ticket handoff

See the [review and confirmation flow](docs/TICKET_HANDOFF.md). Tickets are saved locally; live chat and Zoho sync are off.

## Zoho Desk (optional)

See the [Free Edition and OAuth setup guide](docs/ZOHO_DESK_SETUP.md). Only environment placeholders are present; sync is not active.

## API module layout

Use class-based HTTP handlers in `apis.py` and keep route declarations in `urls.py`. Related endpoints with their own route prefix have a feature package, for example `orders/history/` and `accounts/addresses/`. Keep business logic in services/models, not URL modules.

Catalog and health use Django REST Framework classes. Existing session-backed interfaces use small Django View bases from `core/http.py` to preserve their JSON/error contracts, explicit CSRF checks on writes (including anonymous login and signup), and no-cache headers. Customer permissions and order ownership remain backend checks. The refactor does not change paths, models or data.

## Build next

1. Read the [model blueprint and migration plan](docs/MODELS.md). The [saved address book](../frontend/docs/SAVED_ADDRESSES.md) is implemented in migration `accounts.0003_address`. Continue with order-linked support conversations after order history and demo shipment tracking; password recovery remains pending. The custom user migration is complete; the older SQLite database is archival only.
2. Use the [backend specification](docs/BACKEND_PLAN.md) for API contracts, workflows and later integrations.
3. Build one model group at a time. Record migrations, seed steps, checked behavior and limitations in the docs alongside the code. Before merging a model group, run tests against PostgreSQL rather than relying only on SQLite.
