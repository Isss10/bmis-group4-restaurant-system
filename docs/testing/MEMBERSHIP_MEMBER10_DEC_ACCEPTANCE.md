# Member10 December acceptance and handoff

Verification date 1 December 2026. The membership and engineering checks below
use `main` at `38b41aa` as their base. The reservation checks use M2's branch at
`3041936`. This record supplies Member10's evidence for DDL tasks 3, 10, 16 and
18. Chapter 8 explains the implemented membership flow.

## Reservation handoff

Member10's two compatibility tests were rebased onto `3041936` in
[PR #41](https://github.com/Isss10/bmis-group4-restaurant-system/pull/41).
The historical data test still applies the authentication revision `0004`
to a pre-existing `0003` schema. A separate empty-database test exercises the
head, and the migration graph must have a single head. The 27 targeted tests
passed. A local integration of M2 `3041936`, M3 `0782232` and Member10 `6ad784d`
passed 470 unit tests with two MySQL-dependent skips and 89.09% coverage. It had
one Alembic head, `b7e4c1a9d2f3`, and passed the Ruff and Black checks.

[PR #47](https://github.com/Isss10/bmis-group4-restaurant-system/pull/47) changes
the customer cancellation assertion to `CANCELLED` to match the new wire
contract. The permission and resource ownership assertions still apply. The
current membership frontend does not consume any reservation status value.
The two targeted checks on #47 passed, covering customer cancellation ownership
and status spelling across the customer and staff routes. The casing change is
staged in that contract PR for the subsequent release.

The production merge has a newer base. Integrating the same three branches
with `main` at `38b41aa` showed an additional conflict in the Member10 schema
test and two Alembic heads: `b7e4c1a9d2f3` from #34 and `m4_order_member` from
#45. This follow-up brings the same branch-independent Member10 schema test to
`main`, so the test file can merge consistently. M2 and M8 still need to agree
on the migration graph and verify the resulting single head before #34 merges.

## Staff completion and loyalty

The integrated staff completion path uses the stored order owner's verified
account ID. It passes the stored order ID, order total, staff identity, and
request ID to loyalty inside the ongoing order transaction. The ledger and the
customer's own membership summary are the acceptance points for the award.
The new [Member10 route tests](../../tests/unit/test_member10_loyalty_acceptance.py)
use real logins and an isolated SQLite database created by Alembic. A ¥25.98
order earns two points for its verified owner. The other customer receives no
award, the customer cannot complete the order as staff, and a repeated completion
does not award points again. The earnings audit uses the staff request ID.
The tier test checks each transition one cent below and exactly at its threshold,
along with the four seeded discounts. All 18 targeted tests passed with the
existing loyalty API and service suites, which also cover redeeming points
across earning lots, expiry and coupon rules.

The [requirements register](../requirements/REQUIREMENTS.md#61-membership-defaults-in-the-running-application-on-1-december)
records the inclusive tier thresholds, order-based points calculation, and
coupon order. The application uses 365 elapsed days for expiry. The original
12-calendar-month proposal remains a policy question for the group.

## T9b evidence for the engineering report

| Area | Verification at `38b41aa` | Outcome |
|---|---|---|
| A01 access control and A07 authentication | `test_membership_api.py`, `test_membership_authorization.py`, `test_membership_schema.py` and `test_audit.py` | 137 tests passed. Includes four-role access, ownership, account deactivation, session invalidation, refresh and CSRF handling, audit redaction and rollback. |
| A02 cryptographic controls and A05 configuration | `test_security.py` and `test_config.py` | 85 tests passed. Password and token validation, production configuration requirements and error cases were exercised. |
| Static analysis | Bandit medium and high findings in the Member10 service, account repository and membership router | Passed. |
| MySQL transaction checks | `tests/integration/test_membership_mysql.py` | All six cases collected locally. The previous full run with a MySQL service is [PR #40 CI](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/45206811771). |

Account audit data stays correlated with the request ID. The verification
covers rollback of account state and session revocation when its audit write
fails. The loyalty completion audit adds the actor, role, order and points on
the route used for staff order completion. M1 can use this evidence to update
the shared OWASP and audit report. The group-wide regression and concurrency
evidence is maintained by the assigned module owners.
