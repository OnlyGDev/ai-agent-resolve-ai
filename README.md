# Resolve AI

Ecommerce customer support platform with an independent demo storefront. Store branding is still to be selected.

## Stack

React + JavaScript + Vite frontend. Django 5.2 LTS + Django REST Framework backend.
PostgreSQL is the local development database after the custom user migration. The original SQLite bootstrap file is preserved; pgvector and AI capabilities will be added later.

## Structure

```text
ecommerce-support-platform/
├── frontend/          # React application
├── backend/           # Django API and admin
├── frontend/docs/    # Frontend page and experience specification
├── backend/docs/     # Backend architecture and implementation plan
└── docs/             # Shared overview, scope and delivery plan
```

## Prerequisites

- Node 26.13.1 (`nvm install` then `nvm use` in this directory)
- Python 3.11+

## Backend

See the [backend README](backend/README.md) for current setup and the [model blueprint](backend/docs/MODELS.md) for the implementation sequence.

Open a terminal in this project directory:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements/local.txt
cp -n .env.example .env  # First setup only; preserve any existing configuration.
# Set a local secret and DATABASE_URL in .env before continuing.
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Use the backend README to configure a dedicated PostgreSQL database and `DATABASE_URL` before running migrations. Do not migrate the preserved bootstrap SQLite file.
API health: http://127.0.0.1:8000/api/health/
Admin: http://127.0.0.1:8000/admin/ (create a local account with `python manage.py createsuperuser`).

## Frontend

In another terminal, from the project directory:

```bash
nvm use
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 to view the demo storefront. Studio Shop loads four synthetic products and their illustrations from Django. Run both servers and seed the demo catalog using the backend README. To verify the backend separately, open http://localhost:5173/api/health/ with both servers running.
Vite proxies `/api`, `/admin` and `/static` to Django locally. No CORS configuration is needed for this setup.
The API uses session authentication and defaults to authenticated access; health and catalog reads are public. Customer auth uses Django session cookies and CSRF checks, and profiles require a signed-in customer.
Future session-authenticated writes must include Django's CSRF token.

## Verification

```bash
# In backend with the virtual environment activated:
python manage.py check
python manage.py test
# In frontend with the configured Node version:
npm run lint
npm run build
```

## Current scope

The React and Django foundation and the demo storefront homepage are implemented. The homepage has local product search, category filters, product previews, and a [frontend-only support assistant](frontend/docs/SUPPORT_ASSISTANT_UI.md) with scripted replies. Customer registration, sign-in, sign-out, profile editing and the [saved address book](frontend/docs/SAVED_ADDRESSES.md) are implemented. See [customer accounts](frontend/docs/CUSTOMER_ACCOUNTS.md). The [cart and demo checkout](frontend/docs/DEMO_CHECKOUT.md) are implemented and create simulated orders. The [order history and simulated tracking](frontend/docs/ORDER_TRACKING.md) are implemented. Dedicated catalog pages, password recovery, live chat, AI tools, RAG, tickets, approvals and integrations are not implemented. See the [homepage milestone and test checklist](frontend/docs/STOREFRONT_HOMEPAGE.md).

Next milestone: [support assistant customer stories and intake guide](docs/SUPPORT_ASSISTANT_GUIDE.md).
Start with [the documentation guide](docs/README.md), then review the [frontend experience](frontend/docs/FRONTEND_PLAN.md) and [backend plan](backend/docs/BACKEND_PLAN.md).

## Production

The Vite proxy and Django development server are local development tools.
Production needs static frontend hosting, an application server, PostgreSQL, HTTPS,
a secure secret, `DJANGO_DEBUG=False` and explicit allowed hosts.
Serve frontend and API under one origin or configure CORS and CSRF deliberately.
Do not deploy the example secret or expose real credentials in frontend code.
