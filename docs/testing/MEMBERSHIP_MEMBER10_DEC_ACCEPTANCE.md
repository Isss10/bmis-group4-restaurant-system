# Member10 December acceptance and handoff

Verification date 5 December 2026. The baseline is main at `3de1a77` (PR #54).
This record supplies Member10's evidence for DDL tasks 1, 3, 10, 16 and 18.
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

The tier test checks the three spend thresholds (¥500, ¥2,000 and ¥5,000), one
cent below each threshold, and all four seeded discounts (0%, 2%, 5% and 8%).
The 18 targeted tests passed, including the existing loyalty API and service
cases for expiration, redemption and coupon rules.

The [requirements register](../requirements/REQUIREMENTS.md#61-membership-defaults-in-the-running-application-on-1-december)
records the current rules. An award expires after 365 elapsed days. The
calculation applies the tier discount, then percentage coupons, then fixed-value
coupons. M4 and the group still need to confirm the expiry wording against the
12-calendar-month proposal and approve the coupon policy.

## T9b evidence for the engineering report

| Area | Verification at `3de1a77` | Outcome |
|---|---|---|
| A01 access control, A07 authentication and A09 audit | `test_membership_api.py`, `test_membership_authorization.py`, `test_membership_schema.py` and `test_audit.py` | 137 passed. Includes four-role access, identity and ownership, account deactivation, session invalidation, refresh and CSRF, rate limits, audit redaction and transactional rollback. |
| A02 cryptographic controls and A05 configuration | `test_security.py` and `test_config.py` | 85 passed. Includes password and token validation and production configuration requirements. |
| Static analysis | Bandit medium and high findings in the Member10 service, account repository and membership router | Zero findings in this scope. |
| MySQL membership | `tests/integration/test_membership_mysql.py` | All six cases were skipped locally because no isolated MySQL test database was configured. [PR #40 CI](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/45206811771) records the earlier MySQL run. |

Account change audits carry a request ID and exclude password and refresh
credentials. The rollback case verifies that an audit-write failure rolls back
both the account change and session revocation. The staff completion test
checks that the points award audit includes the actor, role, order and points.

M1 can use these results in Chapter 11. Group-wide endpoint evidence still
includes staff reservation actor and request metadata (M2/M3), order status
auditing beyond the points award (M3/M5) and review moderation audit (M9).
M4/M7 retain the full MySQL concurrency acceptance and group regression.
