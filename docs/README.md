# Resolve AI — documentation guide

Use these documents to distinguish what is implemented and verified from what is planned. Milestone notes record what actually shipped.

## Read in this order

1. [Product overview and delivery plan](PROJECT.md): purpose, scope, journeys and milestones.
2. [Frontend experience specification](../frontend/docs/FRONTEND_PLAN.md): every page, navigation, detailed flows and implementation order.
3. [Backend implementation specification](../backend/docs/BACKEND_PLAN.md): domain structure, authentication, APIs, data, AI execution and infrastructure.
4. [Storefront homepage milestone](../frontend/docs/STOREFRONT_HOMEPAGE.md): implementation, local setup, test steps, limitations and next steps.
5. [VPS server setup](VPS_SERVER_SETUP.md): from-scratch Hostinger, Python, React, PostgreSQL, and Supervisor setup.
6. [Domain and HTTPS setup](DOMAIN_AND_HTTPS_SETUP.md): DNS, Nginx, and Let's Encrypt.
7. [Firebase frontend deployment](FIREBASE_FRONTEND_DEPLOYMENT.md): chosen split hosting setup for the React frontend and VPS API.

For backend setup and model implementation, start with the [backend README](../backend/README.md) and the [model blueprint](../backend/docs/MODELS.md).

Shared product decisions belong in this folder. Frontend-specific decisions belong in `frontend/docs/`; backend-specific decisions belong in `backend/docs/`.

## Working process

Build one milestone at a time. With every user-facing change, update the closest README or milestone note in the same change. Record what changed and why, how to run or use it, how to reproduce the checks and which ones passed, prototype boundaries, and the next step. Keep the overall status in the project plan in sync; record unverified behavior as unverified.

At the end, assemble the final documentation from these living documents: architecture, API reference, local setup, deployment runbook, operator guide, evaluation results, limitations and portfolio case study.
