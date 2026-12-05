# Resolve AI for Studio Shop

Resolve AI is the support assistant inside **Studio Shop**, a demo storefront for home-studio gear and desk essentials. Shoppers can ask about an order, pick up a saved conversation, or review an issue report before sending it to support.

![Studio Shop storefront with the Resolve AI support panel open](backend/docs/assets/studio-shop-support.png)

*An early demo screenshot of the storefront and the Support Assistant’s Messages tab.*

## What you can try

- **Ask for help anywhere.** Open the floating **Get help** button to start or resume a conversation, access messages, or view open tickets.
- **Check an order.** Signed-in shoppers can check their own order status. From an order or tracking page, the assistant already knows which order they’re viewing.
- **Send a report to support.** Review and edit a draft first. Submitting creates a local ticket and closes the chat without asking for a rating. When Zoho Desk sync is enabled, the worker sends the report and reads status changes back.
- **Rate a resolved chat.** If the assistant solved the issue, the shopper can leave a star rating before ending the conversation.

Studio Shop is a demo. Checkout and shipments are simulated; the store does not charge customers.

## Stack

React and Vite on the frontend; Django 5.2, Django REST Framework, and PostgreSQL on the backend. The support assistant uses the OpenAI API, and chat updates use WebSockets.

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
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for the backend environment

## Backend

See the [backend README](backend/README.md) for current setup and the [model blueprint](backend/docs/MODELS.md) for the implementation sequence.

Open a terminal in this project directory:

```bash
cd backend
uv venv --python 3.11 .venv
uv pip sync --python .venv/bin/python requirements/local.txt
source .venv/bin/activate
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
cp -n .env.example .env.development.local  # Keep an existing local override.
npm run dev
```

Open http://localhost:5173 to view the demo storefront. Studio Shop loads four synthetic products and their illustrations from Django. Run both servers and seed the demo catalog using the backend README. To verify the backend separately, open http://localhost:5173/api/health/ with both servers running.
Vite proxies `/api`, `/admin` and `/static` to Django locally. Live WebSocket updates use the separate ASGI server described in the [live chat guide](backend/docs/LIVE_CHAT.md). No CORS configuration is needed for this setup.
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

## Project guides

- [Customer accounts](frontend/docs/CUSTOMER_ACCOUNTS.md), [saved addresses](frontend/docs/SAVED_ADDRESSES.md), [demo checkout](frontend/docs/DEMO_CHECKOUT.md), and [order tracking](frontend/docs/ORDER_TRACKING.md)
- [Live chat](backend/docs/LIVE_CHAT.md), [ticket handoff](backend/docs/TICKET_HANDOFF.md), and [Zoho Desk setup](backend/docs/ZOHO_DESK_SETUP.md)
- [Planned Sentry monitoring and bug triage](docs/SENTRY_MONITORING_PLAN.md)
- [Planned ClickUp and GitHub engineering handoff](docs/ENGINEERING_HANDOFF_PLAN.md)

## Production

Start with [VPS server setup](docs/VPS_SERVER_SETUP.md) for Django, then [Firebase frontend deployment](docs/FIREBASE_FRONTEND_DEPLOYMENT.md) and [Domain and HTTPS setup](docs/DOMAIN_AND_HTTPS_SETUP.md).

The Vite proxy and Django development server are local development tools.
Production needs static frontend hosting, an application server, PostgreSQL, HTTPS,
a secure secret, `DJANGO_DEBUG=False` and explicit allowed hosts.
Serve frontend and API under one origin or configure CORS and CSRF deliberately.
Do not deploy the example secret or expose real credentials in frontend code.
