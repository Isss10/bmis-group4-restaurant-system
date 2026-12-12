<!--
  AUTHOR: M10 (RONG CONG)   SUPPORT: M4
  STATUS: technical report chapter
  SOURCES: docs/design/MEMBERSHIP_TECHNICAL_REFERENCE.md, docs/api/MEMBERSHIP_AUTH.md,
           docs/requirements/REQUIREMENTS.md §§4.3 and 6, LOYALTY_API.md
-->

# 8. Implementation — Membership & Loyalty

Objective (c) connects a customer's account to the services that use that identity.
Member10 implements authentication, role enforcement and auditing of account
changes. Member4 owns the loyalty ledger, tiers, coupons and their business audits.
PR #10 (`44f3ae4`) introduced membership authentication. PR #42 added the loyalty
service and API, PR #45 integrated points awards into order completion, and PR #54
connected authenticated customer ordering with reservation linkage.
[Authentication](https://github.com/Isss10/bmis-group4-restaurant-system/pull/10) ·
[Loyalty integration](https://github.com/Isss10/bmis-group4-restaurant-system/pull/42) ·
[Order completion](https://github.com/Isss10/bmis-group4-restaurant-system/pull/45) ·
[Customer booking and ordering](https://github.com/Isss10/bmis-group4-restaurant-system/pull/54)

## 8.1 Registration and authentication (FR-MEM-01)

The application recognises `customer`, `waiter`, `manager` and `admin`. Public
registration creates a customer. The server validates and normalises the email
and relies on a database uniqueness constraint to enforce one account for the
normalised address even when registrations race. The membership service provides
a bootstrap operation for the first administrator. Subsequent staff and admin
accounts require an authenticated administrator. The installation guide records
the command status for the verified deployment revision. [Installation and operating guide](../user-manual/MEMBERSHIP_AUTH.md#create-the-first-administrator)

A password is stored as a bcrypt hash. The work factor of 12 makes password
verification deliberately expensive, and the login path verifies the password
before taking the database write lock. Minimum length and bcrypt's 72-byte input
bound are enforced before hashing. Unknown accounts, bad passwords and inactive
accounts receive the same public authentication failure. Registration and login
are limited to five attempts per minute per source IP by default. The current
in-process limiter counts requests within one API process.

Login issues a 60-minute signed access token and creates a session with a seven-day
absolute refresh expiry. The access token carries the account identifier, role,
session identifier and authentication version. The refresh credential is random
and stored in the browser as a restricted `HttpOnly`, `SameSite=Strict` cookie,
with `Secure` enabled in production. The database holds a digest of the credential.
The browser sends the associated CSRF value when renewing or ending that session.

Renewal rotates the credential in one transaction and saves the old digest until
session expiry. If a previous credential is submitted again, the server revokes
the session, including any successor already issued from it. The session's original
expiry remains in effect. Logout terminates the current session. This design accepts
a database read during authorisation so that a revoked or deactivated session loses
access before its signed access token expires. Chapter 4 §4.6 shows the interactions
among browser, API, application service and data layer.

## 8.2 Role-based access control (FR-MEM-02)

Each protected operation specifies the roles it accepts. The server verifies the
signed token and checks the stored session, account status, current role and
authentication version. It then applies the endpoint's role and resource checks.
Missing credentials produce `401 / 30001`. Invalid, expired or revoked credentials
produce `401 / 30002`. A caller with a valid session and insufficient permission
receives `403 / 30003`. Chapter 2, Table 2.8 gives the shared permission matrix.

The current identity and profile operations look up the account identified by the
session. Reservation creation derives ownership from that same identity. When a
customer cancels a reservation, ownership is checked while its row is locked and
before the update. Review submission also checks that the submitted customer ID
matches the session. That check establishes author identity. The completed-order
and dish eligibility checks belong to the review and ordering services. Chapter 12
records their verification results.

Role and activation changes use a version supplied by the administrator's form.
If another request has already changed the record, the stale edit returns `20004`
and the client reloads before retrying. Authentication writes take a shared policy
row lock. That lock serialises the check for the last active administrator with the
change itself, so two simultaneous permission changes cannot both remove the last
administrator. A role change or deactivation revokes the affected account's old
sessions in the same transaction. The prototype trades parallel authentication
writes for a small, predictable critical section.

Table 8.1. Auth and account endpoints in the running application.

| Method and path (under `/api/v1`) | Access | Purpose |
|---|---|---|
| POST `/auth/register`, `/auth/login` | Public | Create a customer and sign a user into a session. |
| GET `/auth/csrf` | Browser with session cookie | Retrieve proof for the next cookie-authenticated operation. |
| POST `/auth/refresh`, `/auth/logout` | Current session cookie and CSRF proof as applicable | Rotate or revoke the current session. |
| GET `/auth/me`, `/membership/profile` | All authenticated roles, own account | Return current identity or the caller's profile. |
| GET, POST `/users` | Admin | List accounts within pagination bounds or provision an account. |
| PATCH `/users/{id}/role`, `/users/{id}/status` | Admin | Change role or active status using the expected record version. |

## 8.3 Append-only points ledger (FR-MEM-03)

The agreed data model records earnings, redemptions, expirations and adjustments as
separate entries. This preserves the event that changed the balance and allows an
auditor to reconstruct it. A balance stored as a single mutable field would require
extra coordination for competing redemptions and a second mechanism to explain
earlier changes. A ledger preserves that history, while the service still needs
transactional allocation to prevent two requests from spending the same points.

The loyalty service associates each earning event with its order identifier and
rejects duplicate earning from a retried order-completion event. Each earning lot
has its own expiry. Redemption consumes eligible lots and adds allocation records,
while expiry can remove the remaining portion of a lot without rewriting the
original earn event. For example, after earning 8 points and redeeming 3, expiry of
the original lot removes the remaining 5. The ledger keeps all three movements.

The implemented calculation awards one point per complete ¥10 of the order amount
and sets each award's expiry 365 days after earning. ¥9.99 earns no points, ¥10
earns one point and ¥29.99 earns two. The earlier proposal specifies 12 calendar
months, which can differ across a leap day. The requirements register records the
implemented behaviour and keeps the expiry policy decision open for team review.
[Requirements §6.1](../requirements/REQUIREMENTS.md#61-membership-implementation-rules)

PR #45 connects this ledger to the ordering workflow. The customer order endpoint
requires a valid customer session and saves the verified account ID. When the
request includes a reservation, the service checks that it belongs to the customer
and is active. Staff advance the order through its allowed states. When an order
with a member ID reaches `COMPLETED`, the ordering service passes the stored order
ID, member ID, order total and staff audit context to the loyalty service. Order
status, the loyalty event and its audit entry for a positive points award share the
same transaction. Legacy orders with no member ID do not award points.
A customer can see their updated balance and earning history through the membership
summary and ledger endpoints. [Loyalty API](../../LOYALTY_API.md)

## 8.4 Membership tiers (FR-MEM-04)

The loyalty service derives the tier from cumulative qualifying completed-order
spend. Using spend keeps a customer's tier stable when they redeem points. Main's
`0005` migration seeds `BRONZE`, `SILVER`, `GOLD` and `PLATINUM` at spend thresholds
of ¥0, ¥500, ¥2,000 and ¥5,000, with corresponding discounts of 0%, 2%, 5% and 8%.
The service chooses the highest active tier whose threshold the customer meets.
For example, ¥499.99 qualifies for `BRONZE` and ¥500.00 qualifies for `SILVER`
under the initial configuration. A manager or administrator can configure tiers
through the loyalty API. [Tier defaults](../../src/data/migration/versions/0005_add_loyalty_tables.py)

## 8.5 Coupons and discount stacking (FR-MEM-05)

The implemented stacking rule allows a single `EXCLUSIVE` coupon or a compatible
set of `STACKABLE` coupons. The loyalty service applies the tier discount
first, then percentage coupons against the remaining payable amount, and then
fixed-value coupons. It checks the minimum spend against the original subtotal.
It uses a stable ordering within each coupon type, rounds monetary amounts to
cents and caps discounts at the payable balance. Ownership, availability and
validity checks apply before calculation. An exclusive coupon excludes another
coupon. The tier discount also applies for an exclusive coupon.

For a ¥100 order with no tier discount, a 10% coupon followed by a ¥20 coupon
leaves ¥70 payable. Reversing the order leaves ¥72 payable, so ordering is part of
the contract the customer sees. With an eligible 5% tier discount, a 10% coupon
and a ¥20 coupon, the service produces ¥65.50. The quote operation computes the
amount without consuming a coupon. Redemption binds a validated coupon to the
order and locks the ownership row so a competing request cannot consume it twice.
This is the behaviour shipped in PR #42. Chapter 2 §2.6 records the status of the
team's policy review. [Loyalty API](../../LOYALTY_API.md)

## 8.6 Auditing membership changes (FR-MEM-06)

Account creation, role changes and activation changes append an audit event in the
same transaction as the mutation. Entries identify the actor, action and target,
include the safe before/after state where applicable and carry the request ID.
Passwords, password hashes and refresh credentials are excluded. For example, a
role-change entry records the previous and new roles, while the session records
are revoked as part of that same change. If the audit write fails, the transaction
rolls back the permission change and session revocation. Tests of the loyalty service
verify audit events for points awards and manual adjustments. Chapter 11 covers the
shared audit subsystem and the scope of its verification.

## 8.7 Frontend and verification

The membership Vue client keeps the access token in memory. On page reload it can
restore the session through the protected cookie and refresh flow. Concurrent
requests share one refresh operation, preventing duplicate rotations from the same
page. The client reads the shared response envelope and uses the returned role to
show the relevant UI. The API supplies the permission decision on every protected
operation. The membership screens cover customer registration and profile access,
as well as administrator account creation, role and status changes.

The API tests exercise registration, the refresh lifecycle, invalidation, role
changes and failure atomicity. The cross-module authorisation tests use tokens from
real login requests and check both the response and stored reservation ownership.
The schema tests check the relationship between migrations and model metadata.
PR #40 restored the MySQL membership integration suite in isolated test schemas.
Its CI run passed the integration job, which exercises duplicate registration,
session rotation, concurrent administrator changes, transactional audit rollback
and preservation of data across an authentication migration. PR #45 adds a staff
order test for the loyalty award, and PR #42 supplies loyalty API, service and
MySQL test cases. [PR #40 CI run](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/45206811771) ·
[Staff order test](../../tests/unit/test_staff_api.py) ·
[Loyalty MySQL tests](../../tests/integration/test_loyalty_mysql.py)
The end-to-end verification covers customer login, confirmation of a reservation,
ordering against that reservation, staff completion and the updated membership
ledger. It also checks the three tier transitions at their thresholds and one cent
below.
[Membership and loyalty technical reference](../design/MEMBERSHIP_TECHNICAL_REFERENCE.md)
The frontend workflow runs type checking, session handling tests and a production
build. The reservation integration tests cover the seven-state booking model and
verify that historical data survives the membership migration. Chapter 12 reports
cross-module test results and records the remaining release checks.
