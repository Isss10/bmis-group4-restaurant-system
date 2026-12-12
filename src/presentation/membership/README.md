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

In a second terminal, start the membership frontend on port 5175.

```powershell
cd src/presentation/membership
pnpm install --frozen-lockfile
pnpm dev
```

In a third terminal, start the restaurant frontend from the repository root.

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` and use **Sign in or register**. The restaurant
server forwards `/membership/` to port 5175 and `/api/` to the API on port 8000.
Use the same browser origin for ordering and membership. Include that origin in
`APP_CORS_ORIGINS`. The default is `http://localhost:5173`.

## Account and customer operations

1. Sign in as the administrator and use **Create account** under **Account
   management**. Choose **Waiter** or **Manager** and enter the initial password.
   Use a separate browser profile when testing a second account simultaneously.
2. From **Sign in or register**, select **Register** to create a customer
   account. Sign in and choose **Browse restaurant**.
3. Use **Book a Table** to reserve an available slot. Enter the reservation ID
   shown under **My Reservations** when submitting an order from **Menu**.
4. Open **My Account** and select **Sign out**. The restaurant will prompt for
   a customer session before subsequent bookings or orders.

## Validation and deployment

Run these commands from `src/presentation/membership`.

```powershell
pnpm type-check
pnpm test:unit
pnpm build
```

Serve the restaurant build at `/`, the membership build at `/membership/`, and
the API at `/api/` on the same HTTPS site. Add the production origin to the
backend allowlist. The backend sets `Secure` on the refresh cookie in production.

## Sessions and API responses

Both frontends use the same session client. Each keeps its access token in
memory and restores it using the shared `HttpOnly` refresh cookie. The client
serialises refreshes across same-origin tabs in browsers supporting Web Locks
and retries a protected request once after HTTP 401. Sign-in and sign-out clear
the previous in-memory identity in other open tabs.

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
