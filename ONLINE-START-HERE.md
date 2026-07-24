# Put 5-6 Negosyo Online

This package runs the mobile-friendly web app, API, and database as one online system.

## Easiest cloud launch: Render Blueprint

1. Create a **private GitHub repository**.
2. Upload every file and folder from this package to the repository.
3. In Render, choose **New → Blueprint**.
4. Connect the private repository.
5. Render detects `render.yaml`.
6. Review the two resources and apply the Blueprint.
7. When deployment finishes, open the generated `https://...onrender.com` address.

The Blueprint creates:

- the public HTTPS web app and API;
- a managed PostgreSQL database in Singapore;
- automatic database migrations;
- persistent demonstration records;
- secure generated JWT signing secret;
- health and readiness checks.

## Open it on a phone

1. Open the generated HTTPS address in Chrome or Safari.
2. Log in, or tap **Create borrower account**.
3. For the demonstration registration flow, request an OTP and use `123456`.
4. In Chrome, choose **Add to Home screen** or **Install app**.
5. In Safari, choose **Share → Add to Home Screen**.

## Demo accounts

All seeded demonstration accounts use password `demo123`.

| Role | Login |
|---|---|
| Borrower | `09171234567` |
| Agent | `agent@56negosyo.demo` |
| Manager | `manager@56negosyo.demo` |
| Finance | `finance@56negosyo.demo` |
| Support | `support@56negosyo.demo` |
| Risk | `risk@56negosyo.demo` |
| Administrator | `admin@56negosyo.demo` |
| Investor | `investor@56negosyo.demo` |

## Run on a computer without cloud hosting

```bash
cd backend
docker compose up --build
```

Open `http://localhost:8000`.

Without Docker:

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

## Before real customer use

The default `render.yaml` is an **online demonstration environment**. It seeds fictional records, displays the demonstration OTP, and permits mock financial actions.

For a controlled production foundation, use `render-production.yaml` and provide the prompted legal, support, branch, and administrator values. Before real lending, replace all mock integrations with approved providers for OTP, KYC, document storage, payments, disbursement, notifications, monitoring, backups, and fraud controls. Production OTP requests intentionally fail until a provider is integrated.

Do not process real loans or identity documents until the operating entity, legal authority, policies, security controls, and providers are approved.
