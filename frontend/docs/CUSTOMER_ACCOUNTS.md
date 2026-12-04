# Studio Shop customer accounts

Implemented and tested locally on December 4, 2026. This is a demo profile, not a production identity rollout.

## What works

The [account workspace](ACCOUNT_WORKSPACE.md) includes a profile sidebar, saved addresses, order history, and session settings.

- **Account** on the homepage opens `/account/profile`. Signed-out visitors are sent to `/login`; `/signup` creates a customer and starts a session.
- Customers can view their own email and update their first name, last name and optional phone. Email is read-only; users cannot specify another account ID or change roles. Signing out ends the session.
- `accounts.0002_customerprofile` adds a one-to-one profile table in PostgreSQL. Names and email stay on the user model; the phone lives on the profile. Staff accounts use Django admin, not the storefront sign-in flow.

## Run and verify

Run Django and Vite as described in the [project README](../../README.md). Open http://localhost:5173 and select **Account**. Create an account using synthetic details and a test password, save the profile, sign out, and sign back in to verify persistence.

`python manage.py check`, migration checks, 15 account/catalog tests, and frontend lint/build passed. Chrome verified the flow through Vite against PostgreSQL, including sign-in on a mobile viewport. The temporary browser-test account was removed.

## How authentication works

Use the Django session cookie plus a CSRF token from `GET /api/auth/csrf/` on mutations. The browser gets a fresh token for each change because Django rotates it on login. Anonymous profile requests return 401; unauthorized staff access returns 403. Profile and session responses are not cacheable. The local Vite origins are trusted only in debug by default.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/auth/me/` | Current customer identity or `user: null`. |
| `POST /api/auth/register/` and `POST /api/auth/login/` | Establish a customer session. |
| `POST /api/auth/logout/` | Clear the session. |
| `GET/PATCH /api/account/profile/` | Read or update the signed-in customer's own profile. |

## Not implemented

The [saved address book](SAVED_ADDRESSES.md) is also implemented. The [demo checkout](DEMO_CHECKOUT.md) uses the customer session and saved addresses. Customers can see their [own order history and tracking](ORDER_TRACKING.md). No email verification, password reset or email changes. Before any public deployment, configure HTTPS and secure cookies, trusted production origins, shared/edge rate limits, and recovery or verification controls. The current login/registration throttling uses the local process cache.
