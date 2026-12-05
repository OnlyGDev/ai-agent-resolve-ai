# Resolve AI domain and HTTPS setup

Follow the [VPS server guide](VPS_SERVER_SETUP.md) first. This guide covers only the public hostname, Nginx, and TLS. It does not mean the site is already live.

## Chosen split hosting: Firebase frontend and VPS backend

Follow [Firebase frontend deployment](FIREBASE_FRONTEND_DEPLOYMENT.md) for `resolveai.onlyg.dev`. **Only `api-resolveai.onlyg.dev` points to the VPS.** For the VPS steps below, use `api-resolveai.onlyg.dev` as the DNS record, Nginx server name, certificate and health-check hostname. Its Nginx site proxies API and WebSocket traffic and serves collected Django assets; it does not serve React or use a SPA fallback. CSRF, CORS, and WebSocket origins still use the **frontend** origin `https://resolveai.onlyg.dev` as detailed in the Firebase guide.

## Current backend HTTPS rollout

Namecheap's `api-resolveai` A record resolves to the VPS. The Nginx site `resolve-ai-public` redirects HTTP to HTTPS and uses a Let's Encrypt certificate obtained with Certbot's webroot at `/var/www/resolve-ai-acme`. The renewal timer is active and a deploy hook reloads Nginx after renewal. Keep port 80 available for the ACME challenge.

The first public routes are [Django Admin](https://api-resolveai.onlyg.dev/admin/) and [API health](https://api-resolveai.onlyg.dev/api/health/). The admin still requires a Django staff login; Nginx rate-limits its login endpoint and marks authentication cookies secure over HTTPS. The integration API and WebSocket remain private until the React connection is ready. The Django service and SSH tunnel are still bound to loopback.

The walkthrough below also preserves the single-host alternative. Do not apply its `resolveai` A record or Let's Encrypt commands verbatim when Firebase owns the frontend hostname.

## 1. Point the subdomain to the VPS

At the authoritative DNS provider for `onlyg.dev`, create one **A record**: name `resolveai`, value the VPS public IPv4 address, and automatic TTL. Do not change the apex, portfolio, nameserver, or email records. Do not add an AAAA record unless the VPS is ready to serve the same site over IPv6. Verify from an external machine:

```bash
dig +short A resolveai.onlyg.dev
dig +short AAAA resolveai.onlyg.dev
```

## 2. Prepare the public Nginx site

Use `resolveai.onlyg.dev` as the server name. Allow ports 80 and 443 in the host/provider firewall for the public site and retain authorized SSH access. Do not expose PostgreSQL or Uvicorn. Prepare an HTTP virtual host for certificate issuance; keep customer routes unpublished until the HTTPS and access checks below pass.

For the HTTPS virtual host, serve the customer-only build with SPA fallback for customer routes and serve Django’s collected assets at `/static/`. Proxy `/api/` and `/ws/support/` to `http://127.0.0.1:8000`, preserving the request path and Host. Set `X-Forwarded-Proto` from Nginx's `$scheme`, not from a client-supplied header. Enable HTTP/1.1 and forward Upgrade and Connection headers for the WebSocket route. Block `/admin/` and the staff preview from the public site unless separately protected; a hidden menu is not protection.

In Django set `DJANGO_ALLOWED_HOSTS` to the public hostname plus the loopback name used for health checks. Set `DJANGO_CSRF_TRUSTED_ORIGINS` and `SUPPORT_WEBSOCKET_ORIGINS` to `https://resolveai.onlyg.dev`. The checked-in project still needs secure session and CSRF cookies and deliberate trusted HTTPS proxy handling before launch. Only trust Nginx's forwarded protocol header when Django is reachable exclusively through the trusted proxy for public traffic. Retest `manage.py check --deploy` and address warnings. Use `nginx -t` before every reload.

## 3. Issue and renew the Let's Encrypt certificate

Install Certbot with the Nginx plugin using [Certbot's Nginx instructions](https://certbot.eff.org/instructions?ws=nginx&os=snap). After public DNS matches the VPS and HTTP validation can reach it, run as the administrator:

```bash
nginx -t
certbot --nginx --redirect -d resolveai.onlyg.dev
certbot renew --dry-run
```

Verify that automatic renewal is enabled. Port 80 must remain reachable for HTTP validation and the redirect. Use HTTPS in the browser; .dev is HTTPS-only in modern browsers.

## 4. Verify before sharing

```bash
curl -I http://resolveai.onlyg.dev
curl -fsS https://resolveai.onlyg.dev/api/health/
```

Check that HTTP redirects to HTTPS, the certificate matches the domain, and the built site and assets load. Verify synthetic sign-in and order lookup, secure cookies, and WSS support. Check the staff and admin routes are not public. If Zoho is enabled, verify one synthetic ticket moves from submission to closure and disappears from the shop's open list. Live DNS, certificate renewal, and these smoke checks must be verified on the actual deployed site before calling it ready.
