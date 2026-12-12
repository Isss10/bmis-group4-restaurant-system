# Membership Installation and Operating Guide

This guide covers local deployment, customer account use and administrator
operations for the membership module. [Project installation](../../INSTALL.md) ·
[Membership authentication API](../api/MEMBERSHIP_AUTH.md) ·
[Membership and loyalty technical reference](../design/MEMBERSHIP_TECHNICAL_REFERENCE.md)

## Prepare the backend

From the repository root, create a Python virtual environment and install the
project dependencies. Use Python 3.11 or 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Configure the address, database name, username and password for a MySQL 8
database created for this deployment. Set `APP_JWT_SECRET_KEY` in the local
`.env` using a value generated for this installation. Keep the configuration
file outside version control. Apply all migrations from the repository root.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
alembic upgrade head
```

## Create the first administrator

Initialise the administrator on a fresh database before opening registration.
The command prompts for a password of at least 12 characters and at most 72
UTF-8 bytes. Replace the example address with the deployment administrator's
email. Use the account management interface for subsequent account creation.

```powershell
python scripts/bootstrap_admin.py --email admin@example.com --display-name Administrator
```

**Installation issue on the verified main revision `0d47197`.** The current
script entry point exits without creating an account. The first-administrator
step requires a revision with the bootstrap command restored. Confirm account
creation by signing in and opening account management before opening public
registration. [Script regression](https://github.com/Isss10/bmis-group4-restaurant-system/pull/30)

## Run the application

Start the API from the repository root.

```powershell
uvicorn src.presentation.api.main:app --reload --host 127.0.0.1 --port 8000
```

The development API documentation is available at
`http://127.0.0.1:8000/docs`. In a second terminal, use Node.js 22 and pnpm 11
to start the membership frontend.

```powershell
cd src/presentation/membership
pnpm install --frozen-lockfile
pnpm dev
```

Open `http://localhost:5173`. Vite proxies `/api` to
`http://127.0.0.1:8000`. If the frontend is opened on another origin, add it to
the backend `APP_CORS_ORIGINS` allowlist. Use separate browser profiles or
private sessions when testing accounts at the same time.

## Customer accounts

1. Open registration, enter an email address, display name and password, then
   submit. The application assigns the customer role.
2. Sign in with the registered account to view the profile and current role.
3. Reload the page to restore an active session through the refresh cookie.
4. Sign out to revoke the current browser session.

The profile page displays account details. Points, membership tiers and coupons
are served by the loyalty API. Wait for the specified retry period if the
server returns HTTP 429. [Loyalty API](../../LOYALTY_API.md)

## Account administration

1. Sign in with an administrator account and open account management.
2. Use account creation to enter the new user's details and role.
3. Review the confirmation before changing a role or activation status.
   Successful changes revoke the affected account's existing sessions.
4. If a version conflict occurs, reload the account list before retrying.

The service protects the last active administrator. It records account creation,
role changes and status changes in the audit log. Use the request ID when
reporting an error and keep credentials private.

## Verification and deployment

Run the frontend type checks, unit tests and build from
`src/presentation/membership`.

```powershell
pnpm type-check
pnpm test:unit
pnpm build
```

Use an isolated database in the testing environment when running MySQL
integration tests. For production, serve `dist/` and `/api` from the same HTTPS
site. Configure the production origin allowlist and use a dedicated database
account and JWT secret. [Testing and evaluation](../report/12-testing-evaluation.md)
