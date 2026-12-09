# Member10 December acceptance and handoff

This record supplies Member10's evidence for DDL tasks 1, 3, 10, 16 and 18.
The 5 December acceptance used main at `3de1a77` (PR #54). The 8 December
T9b retest used main at `656fa6c` (PR #66), after the Member10 tests and
report changes merged in [PR #48](https://github.com/Isss10/bmis-group4-restaurant-system/pull/48)
and [PR #60](https://github.com/Isss10/bmis-group4-restaurant-system/pull/60).
[Requirements](../report/02-requirements.md) ·
[Membership implementation](../report/08-implementation-membership.md)

## Reservation contract and migration

Member10 rebased the reservation compatibility work in [PR #41](https://github.com/Isss10/bmis-group4-restaurant-system/pull/41)
onto M2's `3c9e845`. [PR #47](https://github.com/Isss10/bmis-group4-restaurant-system/pull/47)
then integrated the seven-state reservation workflow and the compatibility
tests into main. The owner-only cancellation test now expects the uppercase
API status `CANCELLED`. The historical schema test exercises the membership
revision `0004` starting with data at `0003`. The schema tests passed on main.

`alembic heads` returned one head, `e72085d06f5b`. This order-reservation revision
follows `b7e4c1a9d2f3`, the merge point for the reservation and order-member
migration branches.

## Booked order, staff completion and loyalty

The [Member10 acceptance tests](../../tests/unit/test_member10_loyalty_acceptance.py)
use real logins and an isolated SQLite database created by Alembic. A customer
holds and confirms a reservation, submits a ¥25.98 order linked to it, and staff
complete the order through the allowed transitions. The customer's balance stays
at zero before completion. Completion earns exactly two points for the verified
owner, with one earnings ledger entry. Another customer's balance stays at zero,
the customer cannot complete the order as staff, and a repeated completion
does not award points again. The earnings audit records the staff identity and
the completion request ID.

The four seeded tiers start at ¥0, ¥500, ¥2,000 and ¥5,000, with discounts of
0%, 2%, 5% and 8% respectively. The tier test checks the three upgrade
thresholds at the exact amount and one cent below.
The 18 targeted tests passed, including the existing loyalty API and service
cases for expiration, redemption and coupon rules.

The [requirements register](../requirements/REQUIREMENTS.md#61-membership-defaults-in-the-running-application-on-1-december)
records the current rules. An award expires after 365 elapsed days. The
calculation applies the tier discount, then percentage coupons, then fixed-value
coupons. M4 and the group still need to confirm the expiry wording against the
12-calendar-month proposal and approve the coupon policy.

## 8 December T9b retest for Chapter 11

The checks below cover membership authentication, authorization and account
audit on `656fa6c`. OWASP category numbers follow the 2021 edition used in
the [engineering report](../report/11-engineering-quality.md).

| Area | Verification at `656fa6c` | Outcome |
|---|---|---|
| A01 access control, A07 authentication and A09 audit | `test_membership_api.py`, `test_membership_authorization.py`, `test_membership_schema.py` and `test_audit.py` | 137 passed. Covers login and rate limiting, refresh rotation and CSRF checks, revocation on logout or account changes, the four-role access matrix, reservation ownership, and account audit metadata, redaction and rollback. |
| A02 cryptographic controls and A05 configuration | `test_security.py` and `test_config.py` | 85 passed. Includes password and token validation and production configuration requirements. |
| Staff-to-loyalty handoff | `test_member10_loyalty_acceptance.py`, `test_loyalty_api.py` and `test_loyalty_service.py` | 18 passed. Includes a confirmed reservation, member order, staff completion, a single points award, and an audit row tied to the completing request. |
| Static analysis | Bandit on the membership service, account repository, membership router, and shared security and audit helpers | Zero medium or high findings across 1,255 lines scanned. |
| Main CI | [GitHub Actions run](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/47960892111) | All nine checks passed, including Security scan, Unit tests, MySQL Integration & concurrency tests and the aggregate CI gate. |

The local suites in the table passed 240 tests. Alembic reports the single
head `e72085d06f5b`. The local retest used the unit-test database fixtures.
The [main CI MySQL job](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/47960892111/job/147122872365)
ran all six cases in `test_membership_mysql.py` to completion. They cover
concurrent registration and session refresh, last-admin protection, audit
rollback, and membership migration data preservation. The job reported nine
passes across the selected integration suite.

Account creation and changes carry the actor and request ID. The audit tests
verify credential redaction, including nested fields and before/after snapshots.
The account failure case checks that an audit-write failure rolls back the
account change and session revocation. Staff completion supplies the actor
and request ID to the points-award audit.

## 9 December closeout

On main at `73d61bc` (PR #74), all 240 Member10 tests above passed again.
The scoped Bandit scan found zero medium or high findings. The migration
head remains `e72085d06f5b`. The [main CI run](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/48296025503)
passed all nine checks, including the frontend gate pointed at the current app.

For the shared Chapter 11 result, M1 can use this evidence alongside the
[repository-wide OWASP update](../design/OWASP_TOP10_HARDENING.md) from
[PR #68](https://github.com/Isss10/bmis-group4-restaurant-system/pull/68).
That update covers order-state and moderation audit changes. The staff
reservation endpoint's actor and request ID still need confirmation by M2/M3.
