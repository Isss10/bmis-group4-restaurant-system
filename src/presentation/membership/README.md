# Membership Frontend

The membership frontend is a standalone Vue 3 application built with TypeScript,
Pinia and Element Plus. Customers can register for an account. Customers,
waiters, managers and administrators can sign in and view their account details.
Administrators can create accounts and change account roles and activation
status. Points, tiers and coupons are available through the
[Loyalty API](../../../LOYALTY_API.md).

## Local development

After setting up the backend, start the API from the repository root. See the
[membership operating guide](../../../docs/user-manual/MEMBERSHIP_AUTH.md) for
database setup and administrator provisioning.

```powershell
uvicorn src.presentation.api.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal, start the frontend from its project directory.

```powershell
cd src/presentation/membership
pnpm install --frozen-lockfile
pnpm dev
```

Open `http://localhost:5173`. Vite proxies requests under `/api` to
`http://127.0.0.1:8000`. Include the browser's frontend origin in the
backend's `APP_CORS_ORIGINS` setting. The default is
`http://localhost:5173`. If you open `http://127.0.0.1:5173`, include that origin.

## Validation and deployment

Run these commands from `src/presentation/membership`.

```powershell
pnpm type-check
pnpm test:unit
pnpm build
```

Serve the generated `dist/` files and `/api` from the same HTTPS site in
production. Add the production origin to the backend allowlist. The backend sets
the refresh cookie's `Secure` attribute in production, and development supports
local HTTP.

## Sessions and API responses

The frontend keeps access tokens in memory. On page reload, it restores the
session through the `HttpOnly` refresh cookie. An authenticated request that
receives HTTP 401 can refresh the session and retry once.

The client validates the standard API envelope fields `code`, `message`,
`data`, `request_id` and `timestamp`. The interface maps Chinese API errors
to English by error code, uses existing English messages when supplied, and
displays the request ID when available.

| API code | Meaning | Client handling |
|---|---|---|
| `30001`, `30002` | Credentials are missing, invalid or expired. | Apply the HTTP 401 refresh and retry flow on authenticated requests. |
| `30003` | The account lacks permission. | Display the error and keep the current session. |
| `20004` | The submitted account version conflicts with the stored version. | Reload the account list after a role or status update conflicts. |

See the [membership authentication API contract](../../../docs/api/MEMBERSHIP_AUTH.md)
for endpoint and response details.
