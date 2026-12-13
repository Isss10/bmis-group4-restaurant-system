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

The command prints the administrator ID on success. Confirm account creation by
signing in and opening **Account management**. The bootstrap command requires an
empty user table. Create subsequent staff accounts through **Account management**.
[Administrator bootstrap implementation](https://github.com/Isss10/bmis-group4-restaurant-system/pull/89)

## Run the application

Start the API from the repository root.

```powershell
uvicorn src.presentation.api.main:app --reload --host 127.0.0.1 --port 8000
```

The development API documentation is available at
`http://127.0.0.1:8000/docs`. Start the membership and restaurant frontends in
separate terminals from the same checkout, using Node.js 22 and pnpm 11.

Open `http://localhost:5173/` and select **Sign in or register**. The restaurant
frontend forwards `/membership/` to port 5175 and `/api/` to port 8000. Use
separate browser profiles when testing several accounts at the same time.
[Frontend launch commands](../../src/presentation/membership/README.md#local-development)

## Customer accounts

1. Open registration, enter an email address, display name and password, then
   submit. The application assigns the customer role.
2. Sign in with the registered account to view the profile and current role.
3. Select **Browse restaurant** to reserve a table or order using your reservation ID.
4. Reopen **My Account** or reload the restaurant page to restore the browser session.
5. Select **Sign out** under **My Account** to revoke the current browser session.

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
integration tests. For production, serve the restaurant at `/`, membership at
`/membership/` and the API at `/api/` from the same HTTPS site. Configure the
production origin allowlist and use a dedicated database
account and JWT secret. [Testing and evaluation](../report/12-testing-evaluation.md)
