# Membership and Loyalty Technical Reference

JC2001 BMIS Group 4 · Restaurant Reservation and Food-Ordering System

The membership module covers account registration and authentication, role-based
access, account auditing and the link between completed orders and loyalty
points. These capabilities support Objective (c) and requirements FR-MEM-01
through FR-MEM-06. [Requirements](../requirements/REQUIREMENTS.md) ·
[Implementation chapter](../report/08-implementation-membership.md)

## Authentication and access control

Public registration creates a customer account. The application supports
`customer`, `waiter`, `manager` and `admin` roles. Administrators can provision
accounts, change roles and manage account status. Protected operations check
the current session and account state, then apply the endpoint's role and
resource-ownership rules. The customer reservation tests verify owner-only
cancellation and the `CANCELLED` response state. [Authentication API](../api/MEMBERSHIP_AUTH.md) ·
[Reservation contract integration](https://github.com/Isss10/bmis-group4-restaurant-system/pull/47)

The membership frontend retains the access token in memory. The server uses an
HttpOnly cookie for the refresh credential, rotates it at renewal and checks
CSRF protection on cookie-authenticated mutations. Logout revokes the current
session. A role change or deactivation revokes the affected account's sessions
as part of the account transaction. Account audit records include the actor and
request ID. The audit layer redacts credentials. An audit-write failure rolls
back both the account change and session revocation. [Operating guide](../user-manual/MEMBERSHIP_AUTH.md) ·
[Engineering quality](../report/11-engineering-quality.md)

## Reservation, order and loyalty integration

A signed-in customer can link an order to their confirmed reservation. When
staff complete the order, the application uses the stored order owner and total
to record a single points award. The end-to-end test places a ¥25.98 order,
checks that two points reach its owner and confirms that a repeated completion
creates no second ledger entry. It also verifies the staff identity and
completion request ID in the earnings audit. [End-to-end test](../../tests/unit/test_member10_loyalty_acceptance.py) ·
[Loyalty API](../../LOYALTY_API.md)

| Seeded tier | Minimum cumulative qualifying spend | Discount |
|---|---:|---:|
| Bronze | ¥0 | 0% |
| Silver | ¥500 | 2% |
| Gold | ¥2,000 | 5% |
| Platinum | ¥5,000 | 8% |

The tier tests check the exact upgrade thresholds and the values one cent
below them. The implementation awards one point per whole ¥10 of eligible
order value, with awards expiring after 365 elapsed days. The application
applies the tier discount first, followed by percentage and fixed-value
coupons. The requirements register records the open policy questions about
points expiry and coupon stacking. [Membership rules](../requirements/REQUIREMENTS.md#61-membership-defaults-in-the-running-application-on-1-december)

## Verification evidence

The 8 December verification covered membership behaviour on main at
`656fa6c`. The OWASP references use the 2021 categories documented in
Chapter 11. [Project OWASP assessment](OWASP_TOP10_HARDENING.md)

| Area | Coverage | Result |
|---|---|---:|
| Account access, authentication and audit (A01, A07, A09) | Login, rate limiting, refresh, CSRF, session revocation, role checks, reservation ownership, audit redaction and rollback | 137 passed |
| Cryptographic controls and configuration (A02, A05) | Password and token validation, production configuration guards | 85 passed |
| Loyalty integration | Booked order, staff completion, points idempotency, tier boundaries, redemption, expiry and coupon rules | 18 passed |
| Static analysis | Membership service, repository and router, plus the shared security and audit helpers | 0 medium or high findings across 1,255 lines |
| MySQL membership | Concurrent registration and refresh, last-admin protection, audit rollback and migration data preservation | 6 passed |

The local suites passed 240 tests. The MySQL job reported nine passes across
its selected integration suite, including the six membership cases. All nine
GitHub Actions checks for this baseline passed. [Main CI](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/47960892111) ·
[MySQL job](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/47960892111/job/147122872365) ·
[MySQL tests](../../tests/integration/test_membership_mysql.py)

On 9 December, the 240 local tests and all nine CI checks passed again on main
at `73d61bc`. The scoped Bandit run reported zero medium or high findings.
The verified migration graph had one head at that baseline, `e72085d06f5b`.
The historical upgrade test preserves existing data when applying membership
revision `0004` to a database at `0003`. [Main CI](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/48296025503) ·
[Membership schema tests](../../tests/unit/test_membership_schema.py)
