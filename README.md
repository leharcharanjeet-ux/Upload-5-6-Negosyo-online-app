# 5-6 Negosyo Online Full App

**Tagline:** Puhunan para sa negosyo, malinaw at makatarungan.

A mobile-first online financial-inclusion demonstration for Filipino microentrepreneurs. The web app and API are served from one HTTPS address and use PostgreSQL for persistent shared records.

## Included workflows

- mobile-number borrower registration and mock OTP onboarding;
- secure password login and JWT sessions;
- borrower, agent, manager, finance, support, risk, admin, and investor roles;
- server-enforced role and branch access;
- loan products and transparent fee-inclusive calculator;
- cash-flow affordability and explainable risk recommendations;
- manual manager review with mandatory reasons;
- loan offer and OTP acceptance;
- mock disbursement, schedules, payments, idempotency, and receipts;
- sales and expense records;
- support tickets, formal complaints, hardship, and privacy requests;
- management reports and restricted audit logs;
- installable PWA with offline app-shell caching;
- managed database migrations and first-admin bootstrap;
- Android and iOS wrapper projects retained under `mobile/`.

## Deployment files

- `render.yaml` — online demonstration app and PostgreSQL database;
- `render-production.yaml` — controlled production foundation with no demo data or mock financial actions;
- `backend/docker-compose.yml` — local demonstration;
- `deploy/docker-compose.production.yml` — self-hosted PostgreSQL deployment;
- `ONLINE-START-HERE.fastapi==0.116.1
uvicorn[standard]==0.35.0
sqlalchemy==2.0.41
psycopg[binary]==3.3.4md` — easiest deployment instructions.

## Safety defaults

- minimum repayment term: 63 days;
- maximum configured fee-inclusive APR: 36%;
- no access to contacts, messages, call logs, or location;
- duplicate-payment protection through idempotency keys;
- written reasons for credit decisions;
- investor access restricted to aggregated reports;
- production mode hides demonstration accounts and API documentation;
- production registration fails closed until an approved OTP provider is connected;
- demo and production behavior controlled by environment variables.

## Important limitation

This software is not proof of a licence and does not authorize lending. The online demonstration uses fictional records and mock integrations. Real operations require an appropriately authorized Philippine entity, legal and privacy review, secure infrastructure, and approved service providers.
fastapi==0.116.1
uvicorn[standard]==0.35.0
sqlalchemy==2.0.41
psycopg[binary]==3.3.4
