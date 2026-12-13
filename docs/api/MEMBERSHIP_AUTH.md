# Membership Authentication API

This reference covers registration, sessions and account administration for
FR-MEM-01, FR-MEM-02 and the account-audit controls in FR-MEM-06.
[OpenAPI schemas](openapi.json) ·
[Membership and loyalty technical reference](../design/MEMBERSHIP_TECHNICAL_REFERENCE.md)

## Endpoints

| Method and path | Input | Successful response | Access |
|---|---|---|---|
| POST `/api/v1/auth/register` | Email, password and display name | 201 User | Public customer registration |
| POST `/api/v1/auth/login` | Email and password | 200 Session | Public login for existing accounts |
| GET `/api/v1/auth/csrf` | Refresh cookie | CSRF token | Same-site browser |
| POST `/api/v1/auth/refresh` | Refresh cookie and `X-CSRF-Token` | 200 Session and rotated cookie | Active refresh session |
| POST `/api/v1/auth/logout` | Cookie and `X-CSRF-Token` when a cookie exists | `logged_out: true` | Current session, repeatable |
| GET `/api/v1/auth/me` | Bearer access token | Current identity | Any role, own account |
| GET `/api/v1/membership/profile` | Bearer access token | User | Any role, own account |
| GET `/api/v1/users` | Page at least 1 and page size 1–100 | Paginated user list | Administrator |
| POST `/api/v1/users` | Registration fields and role | 201 User | Administrator |
| PATCH `/api/v1/users/{user_id}/role` | Role and current account version | Updated User | Administrator |
| PATCH `/api/v1/users/{user_id}/status` | `is_active` and current account version | Updated User | Administrator |

The user payload contains `id`, `email`, `display_name`, `role`, `is_active`
and `version`. The session payload contains `access_token`, `token_type`,
`expires_in`, `csrf_token` and `user`. The identity endpoint returns `user_id`,
`role`, `token_id` and `expires_at`.

Passwords require at least 12 characters and at most 72 UTF-8 bytes. Display names
contain 1–80 characters after trimming. The API case-folds email addresses and
the database enforces uniqueness. Public registration accepts the three listed
fields and creates a customer. The four roles are `customer`, `waiter`,
`manager` and `admin`.

## Response contract

The API returns `code`, `message`, `data`, `request_id` and `timestamp`.
Success uses code `0` with the payload in `data`. Error responses return
`data: null` and may include field-level errors.

| HTTP status | Code | Meaning |
|---|---|---|
| 401 | `30001`, `30002` | Missing, invalid, expired or revoked credentials. |
| 403 | `30003` | The request failed a role, ownership, origin or CSRF check. |
| 404 | `40001` | The account could not be found. |
| 409 | `10001`, `20004` | Duplicate email, last-administrator protection or stale account version. |
| 422 | `10001` | Input validation failed. |
| 429 | `10001` | The request exceeded its rate limit. The response provides `Retry-After`. |

The API uses a common message for credential failures. Include the `request_id`
when reporting an unexpected response.

## Sessions and browser integration

Protected endpoints use a Bearer token and verify the account, role,
authorisation version and session. The default access lifetime is 60 minutes.
The default refresh lifetime is seven days. The
`APP_REFRESH_TOKEN_EXPIRE_DAYS` setting accepts 1–30 days.

The server stores a digest of each refresh credential. The
`restaurant_refresh` cookie uses `HttpOnly`, `SameSite=Strict` and
`Path=/api/v1/auth`. Production also enables `Secure`. The frontend keeps
its access token in memory and sends the CSRF token on refresh or logout
requests with a cookie. The API validates browser origins on registration,
login and cookie-authenticated session operations.

Refresh rotates the credential and preserves the original expiry. Reuse of a
retired credential revokes the session. The frontend shares one refresh across
concurrent requests. Logout revokes the current session. Account role changes
and deactivation revoke the affected account's sessions. Registration and
login are limited to five requests per minute per source IP by default. That
limit applies per API process.

## Persistence and integration

Membership migration `0004` follows reservation revision `0003` and creates
`users`, `auth_sessions`, `used_refresh_tokens` and `auth_policy_lock`.
The installation procedure applies the repository's migration chain through
its current head. A downgrade from `0004` to `0003` removes membership account
and session data and preserves existing reservation and audit tables.
[Installation](../../INSTALL.md) · [Membership schema tests](../../tests/unit/test_membership_schema.py)

Authentication writes take a policy-row lock to preserve the last-administrator
rule during concurrent changes. The account version detects stale forms. Role
and activation changes commit with session revocation and the audit event.
If the audit write fails, the transaction rolls back.
[MySQL membership tests](../../tests/integration/test_membership_mysql.py)

The account identifier links customer sessions with reservation ownership,
order eligibility and loyalty records. Reservation cancellation checks ownership
before updating the row. Review submission checks the authenticated customer
and completed-order eligibility. [Loyalty API](../../LOYALTY_API.md) ·
[Testing and evaluation](../report/12-testing-evaluation.md)
