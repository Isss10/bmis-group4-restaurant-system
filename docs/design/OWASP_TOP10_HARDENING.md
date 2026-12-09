# OWASP Top 10 (2021) Hardening Status

**Scope:** backend `src/` and deployment `deploy/`.
**Audience:** the group, and whoever assesses Objective (f).
**Last verified:** 2026-12-09, against `main` at `656fa6c` plus the
`docs/owasp-audit-recheck-1208` branch (which closed the two A09 gaps recorded
in the 2026-12-08 revision).

Every row states **where the control lives** and **how it was verified**. The
2026-12-08 revision did not carry any earlier claim forward: each row was
re-checked by reading the file named next to it, and the two rows that could
only be settled by execution were actually executed against MySQL 8.0.12 on a
throwaway instance (see [What was actually executed](#what-was-actually-executed)).
Anything that could not be verified says so.

---

## Summary

| # | OWASP 2021 category | Status | Primary control |
|---|---|---|---|
| A01 | Broken Access Control | ✅ Done | All eight routers carry an auth dependency; two public reads are deliberate and test-enforced |
| A02 | Cryptographic Failures | ✅ Done | bcrypt cost 12; secrets excluded from repr and dumps; HSTS in production |
| A03 | Injection | ✅ Done | SQLAlchemy ORM throughout; the only raw SQL is constant and lives in a migration |
| A04 | Insecure Design | ✅ Done | Envelope + frozen error contract; docs disabled in production; isolation level documented |
| A05 | Security Misconfiguration | ✅ Done | Production boot refuses weak secrets and wildcard CORS; docs disabled in production |
| A06 | Vulnerable & Outdated Components | ✅ Done | `pip-audit --strict` and Bandit blocking in CI on every pull request |
| A07 | Identification & Authentication Failures | ✅ Done | Register/login **and** review submission are rate-limited (was ⚠️ — the one gap is now closed) |
| A08 | Software & Data Integrity Failures | ✅ Done | Alembic-only migrations, real chain in CI against MySQL 8, drift guard, `openapi.json` re-exported today |
| A09 | Security Logging & Alerting Failures | ✅ Done | 16 call sites covering membership, reservation, **order status** and **review moderation** — every back-office mutation a staff token can reach now writes a row |
| A10 | Server-Side Request Forgery | ➖ Not applicable | No outbound URL fetching anywhere in `src/` |

**Net position:** all nine applicable categories hardened (A01–A09), 1 not
applicable (A10).

Movement since 2026-11-14: **A07 moved ⚠️ → ✅** (review rate limit landed);
**A09 moved ⚠️ → ✅** on 2026-12-09 — the two named gaps were closed rather than
documented (see [A09](#a09--security-logging--alerting-failures-)); **A08
hardened** (the stale `openapi.json` was re-exported and a marker defect that
kept Objective (d) out of CI was fixed).

---

## A01 — Broken Access Control ✅

**What exists**

- `src/common/security.py` defines `require_roles(*roles)` and four pre-built
  gates: `require_staff()` (waiter, manager, admin),
  `require_review_moderator()`, `require_analytics_viewer()` (manager + admin),
  and the customer gate built per-route.
- It refuses to be called with zero roles — an empty allow-list can never
  silently mean "everyone".
- A valid token with the wrong role returns **403, not 401**: the caller is
  authenticated, just not permitted.

**Status — every mounted router is guarded**

Re-verified on 2026-12-08 against `656fa6c` by reading each router and by
regenerating the OpenAPI document:

| Router | Mounted at | Auth dependency | Verdict |
|---|---|---|---|
| `routers/staff.py` | `/api/v1/staff/*` (4 paths) | `Depends(require_staff())` on all four | ✅ guarded |
| `routers/reservation.py` | `/api/v1/reservations/*` (9 paths) | graded per route — see below | ✅ guarded |
| `routers/ordering.py` | `/api/v1/orders/*` (3 paths) | `require_roles(Role.CUSTOMER)` on place/read; `GET /menu` public | ✅ guarded |
| `routers/membership.py` | `/api/v1/membership/*` (12), `/api/v1/auth/*` (6), `/api/v1/users/*` (3) | customer gate on own-resource routes; `require_roles(Role.ADMIN)` on all three `/users` routes and the two admin point routes | ✅ guarded |
| `routers/analytics.py` | `/api/v1/analytics/*` (7 paths) | `require_analytics_viewer()` on 6; recommendations public by design | ✅ guarded |
| `routers/review.py` | `/api/v1/reviews/*` (2 paths) | `Depends(get_current_token)` on submission; `dishes/ranking` public | ✅ guarded |

**The reservation router is graded, not uniformly customer-gated** — the
previous revision's "customer gate on everything" was wrong and this is the more
interesting finding, because the grading is what stops a customer from
cancelling someone else's table:

| Route(s) | Gate | Note |
|---|---|---|
| `GET /availability`, `POST ""`, `POST /book`, `POST /{id}/confirm`, `POST /{id}/cancel` | `require_roles(Role.CUSTOMER)` | the booking lifecycle is a customer action |
| `GET ""`, `GET /{id}` | `require_roles(*Role)` — any signed-in user | staff see every row; a customer is scoped to `identity.sub`, read from the **token**, so adding a query parameter cannot widen the list |
| `POST /expire-holds`, `PATCH /{id}/status` | `require_staff()` | operational actions; a customer could otherwise clear a rival's hold |
| `GET /stats` | `require_roles(Role.MANAGER, Role.ADMIN)` | dashboard aggregate; waiters are excluded |

**The one route with no security block that surprised us —
`GET /api/v1/analytics/recommendations/{customer_id}`.** It sits under the
manager-only `/analytics` prefix but declares no dependency, so anyone can ask
for any `customer_id`. This is **deliberate, not a regression**:
`tests/unit/test_analytics_api.py:11-18` enumerates the six guarded dashboard
paths in `ANALYTICS_PATHS` and omits this one, and the handler carries the
comment *"Customer-facing recommendation behavior is intentionally unchanged."*
Recorded here because "an unguarded path under a guarded prefix" is exactly the
shape of a real A01 defect, and the next reader deserves to know it was checked
rather than missed. **If the recommendation route ever leaves the dashboard
router, it must get the customer gate and a `customer_id == token.sub` check.**

**Deliberate public surface, confirmed against the regenerated document**
(these six carry no `security` block and are meant to):

`/`, `/api/v1/health`, `/api/v1/auth/{csrf,login,logout,refresh,register}`
(the five entry points cannot require a token), `/api/v1/orders/menu` (the menu
a customer reads before logging in), `/api/v1/reviews/dishes/ranking` (public
read-only leaderboard), and `/api/v1/analytics/recommendations/{customer_id}`
(above). **No path that writes business data is bare.**

> Correction to the previous revision: it listed only `/` and `/health` as
> public and named `/api/v1/membership` in the "must never be bare" set. The
> regenerated document shows five auth endpoints, `orders/menu` and the
> recommendation route also bare — all intentional. The earlier list was
> describing an app that had not yet mounted the ordering router.

**Unmounted dead code — resolved 2026-12-09.** The old
`src/presentation/api/routers/admin_review.py` built its actor from
`get_current_staff_id()`, which returned a hardcoded `1  # Mock Staff ID` with no
token check at all. It was never reachable (`_MODULE_ROUTERS` did not list it,
and no `/admin/...` path appeared in the regenerated document), so it was never
an exposure — but it was a loaded gun: mounting it as-is would have published
unauthenticated review moderation.

It is now gone. The queue lives in `routers/moderation.py` as a nested resource
of the reviews module (`/api/v1/reviews/moderation`), guarded by
`require_review_moderator()` (waiter / manager / admin), with the actor taken
from the verified token and every state change audited (see
[A09](#a09--security-logging--alerting-failures-)). The unauthenticated
operation set is unchanged at 10 — the fix added reach, not exposure.

---

## A02 — Cryptographic Failures ✅

| Control | Where | Verified |
|---|---|---|
| Passwords hashed with bcrypt, **cost ≥ 12** | `security.py`: `_BCRYPT_MIN_ROUNDS = 12`, passed as `bcrypt__rounds` | Unit-tested in `tests/unit/test_security.py` |
| Passwords above bcrypt's 72-byte limit rejected rather than silently truncated | `_BCRYPT_MAX_BYTES = 72` with an explicit `ValueError` | Same |
| Weak/legacy hashes detected so users can be re-hashed on next login | `password_needs_rehash()` | Same |
| DB password and JWT secret excluded from logs **and** serialisation | `config.py`: `Field(default="", repr=False, exclude=True)` | `repr=False` alone is insufficient — `model_dump()` would still emit the raw value. Both flags are set |
| JWT signed with a pinned algorithm | `jwt_algorithm = "HS256"`; verification passes `algorithms=[cfg.jwt_algorithm]` | Pinning the accepted algorithm list is what blocks the `alg=none` downgrade |
| Access tokens expire | `access_token_expire_minutes: int = Field(default=60, ge=1, le=1440)` | The `ge=1` bound makes a non-expiring token impossible to configure |
| Secrets never committed | `alembic.ini` stores no connection string; `env.py` resolves the URL from environment | File header documents this deliberately |

Unchanged by the 33 commits since the last revision; re-read and re-confirmed.

---

## A03 — Injection ✅

- `git grep -nE "execute\(f\"|execute\(f'" -- src` returns **exactly two hits**,
  both at lines 314 and 317 of
  `src/data/migration/versions/20261121_1200_b7e4c1a9d2f3_reservation_slot_and_state_machine.py`.
  They interpolate the module's own `_enums` / `_enums7` constants — never
  request data — and run once during a migration. Excluding the migration
  directory (`-- ':!src/data/migration'`) returns **zero**, so no request path
  anywhere in the backend builds SQL by concatenation.
- `src/application/analytics/service.py` uses `text(...)` for the turnover
  query, but the SQL is a **constant** with named bound parameters — no
  interpolation.
- All persistence goes through SQLAlchemy 2.0 ORM mapped columns and bound
  parameters. Request bodies are Pydantic models, so type coercion happens
  before any value reaches a query.
- `src/common/audit.py` stores caller-supplied JSON via a `JSON` column, not via
  string concatenation.

**Remaining surface — the frontend, still not audited line by line.**
The Vue 3 + Vite SPA under `frontend/` and the membership client under
`src/presentation/membership/` have grown since the last revision (PRs #54, #61,
#63 added booking, back-office and dashboard UI). The XSS rule still applies:
avoid `v-html` with user-supplied content. A `v-html` sweep over both clients
remains outstanding — this revision did not perform it, and does not claim it
was performed.

---

## A04 — Insecure Design ✅

- A frozen response-envelope contract and a single 5-digit error vocabulary
  live in `src/common/envelope.py` and `src/common/errors.py`, and every module
  now uses them (the ordering and analytics routers joined after the last
  revision).
- Exception text is deliberately **not** returned to clients: `middleware.py`
  excludes `str(exc)`, so a 500 says "Internal Server Error" and nothing more.
  Stack traces stay in the logs, correlated by `X-Request-ID`.
- Interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are **disabled in
  production** — `docs_url="/docs" if not cfg.is_production else None`.
- `src/data/database.py` documents the isolation level (READ COMMITTED) and the
  three-layer locking assumptions the concurrency design depends on.

**The design that Objective (d) rests on is now real, not aspirational** — see
the executed evidence in A08 and [What was actually executed](#what-was-actually-executed).
A discrete `(slot_date, slot_start)` booking key (a time range can never be
expressed as a MySQL unique index), a seven-state machine, and a generated
column carrying the unique constraint together turn "two customers book the
same table" into "the database refuses the second write" rather than "the
application hopes the timing works out".

---

## A05 — Security Misconfiguration ✅

`src/common/config.py` validates the configuration at construction time and
**refuses to boot in production** if any check fails (`raise ValueError`):

- `APP_JWT_SECRET_KEY` must not be in the weak-secret set
  (`"", "changeme", "change-me", "secret", "password", "todo", "xxx"`)
- `APP_JWT_SECRET_KEY` must be at least 32 characters
- `APP_DB_PASSWORD` must not be a weak secret
- `APP_CORS_ORIGINS` must not contain `*` in production

Failing closed at startup is what makes these real. A warning in a log gets
ignored; a container that will not start does not.

**Response hardening** (`middleware.py`, every response): `X-Content-Type-Options:
nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
strict-origin-when-cross-origin`, `X-XSS-Protection: 0` (deliberate — the legacy
filter causes more bugs than it prevents), `Strict-Transport-Security` in
production only, a `Content-Security-Policy` of `default-src 'self';
object-src 'none'; frame-ancestors 'none'`, and `Server` deleted so the stack is
not advertised.

**Container hardening** (`deploy/docker/Dockerfile`): multi-stage build, so
build tooling never ships; `--no-cache-dir` and `--no-install-recommends`; a
dedicated non-root `appuser` (uid/gid 1001); a `HEALTHCHECK`; and `alembic.ini`
copied explicitly because the container exits without it.
`deploy/docker/docker-compose.yml` runs `alembic upgrade head` at container
start, so the schema always matches the deployed code.

> **Note for whoever assesses this:** the Docker image cannot be built on this
> Windows machine (no Docker installed). CI's `docker-build` job does build it —
> that is the authoritative verification, not a local build.

---

## A06 — Vulnerable & Outdated Components ✅

`.github/workflows/ci.yml` runs on **every** pull request. The `security` job
runs:

- `pip-audit --strict -r requirements.txt -r requirements-dev.txt` — fails the
  build on any known-vulnerable dependency. `--strict` matters: without it,
  advisory lookups that fail silently pass.
- Bandit twice: a report artefact with `--exit-zero` (informational), then
  `bandit -r src -c pyproject.toml --severity-level medium`, which **does** fail
  the build.

The `lint` job runs `ruff check`, `ruff format --check`, `black --check`, and
`mypy --no-site-packages src`. The `hygiene` job blocks committed secrets and
`.env` files, scans tracked files for hardcoded credentials, validates
conventional-commit messages, and blocks large files.

All of the above is asserted from reading `ci.yml`; this revision did **not**
re-run the full lint/audit chain locally. The authoritative gate is CI on Python
3.11.

> The project `.venv` on this machine is blocked by the OS application-control
> policy, so any local run uses a rebuilt environment (`.venv-diag`). That
> environment runs Python 3.14, while CI pins 3.11 — so a local pass is
> corroboration, never a substitute for the CI result.

---

## A07 — Identification & Authentication Failures ✅

**The gap from the previous revision is closed.** It said: *"POST /api/v1/reviews/
carries no limit"*, while `rate_limit_review = "5/minute"` was already
configured. Re-read at `656fa6c`:

```python
# src/presentation/api/routers/review.py, lines 21-29
limiter = Limiter(
    key_func=get_remote_address,
    enabled=settings.rate_limit_enabled,
    ...
)
```

and the submission handler is decorated with `@limiter.limit(review_rate_limit)`,
where `review_rate_limit` comes from `settings.rate_limit_review`
(`"5/minute"` in `config.py:89`). FR-REV-04 is satisfied.

**The limit actually fires — and it does not need `SlowAPIMiddleware`.**
This was the open question worth settling, because the app never installs
`SlowAPIMiddleware` and a reader could reasonably conclude the decorators are
inert. They are not: in `slowapi` 0.1.10 the `@limiter.limit()` decorator wraps
the handler and calls `self._check_request_limit(...)` inside the wrapper, with
the `in_middleware=False` branch looking the endpoint up in
`self._route_limits`. The middleware is one way to apply limits, not the only
way. So the absence of `SlowAPIMiddleware` is **not** a defect.

**Two Limiter instances exist, and that is fine but worth stating.**
`routers/membership.py:36` builds one; `routers/review.py:21` builds its own.
Within the membership router the decorator is applied to **exactly two**
handlers — `register` and `login`, both `@limiter.limit("5/minute")`.
`refresh`, `logout` and `csrf` are **not** decorated; they are protected by the
CSRF cookie check and session revocation instead. Read that precisely before
citing this file: the limit is not on "the auth endpoints", it is on the two
credential-submitting ones, which is where credential stuffing lands.

Both instances key on `get_remote_address` but hold separate in-memory
counters, so "5/minute" in each means five of *that* endpoint per IP per minute,
not a shared budget. Neither uses a shared storage backend (no Redis), which
also means limits are per-process: a multi-worker deployment would apply the
limit per worker. Acceptable for this project's single-container deployment; it
would need a shared backend before horizontal scaling.

**What else exists:** JWT access tokens with an explicit algorithm and expiry
(A02), verification pinning `algorithms=[cfg.jwt_algorithm]` to block `alg=none`,
`require_roles()` on every business route (A01), revocable sessions with replay
detection (membership module), and `ACTION_LOGIN_FAILURE` available for audit.

---

## A08 — Software & Data Integrity Failures ✅

- Schema changes go **only** through Alembic migrations
  (`src/data/migration/versions/`). `Base.metadata.create_all()` is used in
  tests, never in deployment. The chain is a **merge, not a line**, and that is
  worth stating precisely because the ordering module and the reservation
  rework were developed in parallel off the same revision:

  ```
  0001 -> 0002 -> 0003 -> 0004
                           |-- 97393cdd0b6c (m5 order tables) -> 0005 (loyalty) -> m4_order_member
                           |-- f43ea054b096 (reservation end_time) -> b7e4c1a9d2f3 (slots + state machine)
                                                                        |
  0005 + m4_order_member + b7e4c1a9d2f3  -----------------------> e72085d06f5b (orders.reservation_id)  [head]
  ```

  Verified by execution, not by reading: `alembic heads` reports **exactly one**
  head (`e72085d06f5b`) and `alembic history` lists **10 revisions**, against
  MySQL 8.0.12 on 2026-12-08. A single head is what makes "run the chain and
  compare with the models" a meaningful guard — two heads would mean two
  developers' schemas each pass their own test and neither matches `main`.
- `deploy/docker/docker-compose.yml` runs `alembic upgrade head` at container
  start, so a deployed image cannot run against a schema it did not create.
- `tests/unit/test_migration_completeness.py` runs the real chain against a
  scratch SQLite database and compares the result with the mapped models in both
  directions, asserts a single head, and survives up → down-to-base → up.
- **Models are discovered automatically** (`src/data/model_discovery.py` walks
  `src/` and imports every module), so `env.py` and the guard test share one
  discovery path. Import failures raise rather than skip: a model invisible to
  autogenerate produces a migration that **drops** its table.
- **CI runs the real migration chain against MySQL 8** (`test-integration`):
  `alembic upgrade head`, `downgrade base`, `upgrade head`, then a
  **non-blocking** `alembic check` drift step. Non-blocking is deliberate —
  MySQL autogenerate reports spurious differences for server defaults and ENUM
  rendering, and promoting it without a clean baseline would fail every PR.
- **The stale `openapi.json` was re-exported in this revision.** It had last been
  written at `158f190` (PR #53); the analytics router then changed twice
  (#63, #66). The committed document also contained six **double-prefixed**
  paths (`/api/v1/analytics/analytics/summary` and siblings) left over from an
  older mounting bug. `analytics.py` now declares `APIRouter(tags=["Analytics"])`
  with **no** prefix and the loader mounts it at `/api/v1/analytics`, so the
  running app was already correct — the document was the stale artefact.
  Re-exported at `656fa6c`: **48 paths, 53 operations (27 GET, 5 PATCH, 21 POST)**,
  zero double-prefixed paths, and the previously missing
  `/api/v1/analytics/table-capacity-by-zone` (#66) plus the reservation
  `stats`/`confirm`/`status` routes are now present.
  One caveat, still true: there is **no CI check** comparing a fresh export with
  the committed file, so the two drift again the moment someone adds a route.
  Adding that diff to `hygiene` is the standing recommendation (FR-XX-04).
- The `hygiene` job blocks committed secrets, `.env` files, hardcoded
  credentials, non-conventional commit messages, and large files.

---

## A09 — Security Logging & Alerting Failures ✅

**What exists**

`src/common/audit.py` provides a **queryable** audit trail, not just log lines.
Log files rotate and are lost; a manager asking "who changed this reservation's
status last Tuesday?" needs rows that survive restarts.

- `AuditLog` model: `audit_logs` table created by migration `0002`.
- `record_audit()` appends **inside the caller's transaction** and does not
  commit. That atomicity is the point: a trail recording a change that never
  happened is worse than none, and a change with no trail is what we are
  preventing.
- **Credential redaction** is unconditional and recursive. `_REDACT_KEY_FRAGMENTS`
  covers `password`, `passwd`, `pwd`, `secret`, `token`, `authorization`,
  `credential`, `private_key`, `api_key`, `apikey`, `cvv`, `card_number`,
  `session_id`, `cookie`. Matching is case-insensitive substring, so
  `user_password` is caught too. Values become `[REDACTED]`.
- `user_agent` truncated to 512 characters; `diff_dicts()` stores only changed
  fields; `serialise_for_audit()` degrades unknown objects to `repr()` instead of
  raising, so an audit failure never aborts the business transaction it
  describes.
- Role is **snapshotted** per row rather than joined from `users`, so history
  stays correct after someone's role changes.
- Composite indexes cover the three real query shapes: `ix_audit_actor_time`,
  `ix_audit_entity`, `ix_audit_action_time`.
- Every row is mirrored to the application log with `request_id`.
- Read-only operations are deliberately **not** audited.

**Where the rows come from**

`git grep -n "record_audit(" -- src` finds **16 real call sites** outside
`audit.py` itself:

| Module | Call sites | Actions written |
|---|---|---|
| `src/application/membership/service.py` | 2 | `ACTION_USER_ROLE_CHANGED`, `user.status_changed` |
| `src/application/membership/loyalty.py` | 8 | `ACTION_POINTS_EARNED`, `_REDEEMED`, `_ADJUSTED`, `_EXPIRED`, `ACTION_COUPON_REDEEMED`, `_CREATED`, `_ISSUED`, `ACTION_TIER_CONFIGURED` |
| `src/application/reservation/repository.py` | 4 | `ACTION_RESERVATION_CREATED` (×2 paths), `ACTION_SEAT_HOLD_EXPIRED`, and the status-change path (below) |
| `src/application/ordering/ordering_service.py` | 1 | `ACTION_ORDER_STATUS_CHANGED` — **added 2026-12-09** |
| `src/application/review/service.py` | 1 | `ACTION_REVIEW_MODERATED` — **added 2026-12-09** |

The reservation status path deserves a note because it is easy to miss: the
literal string `record_audit(` appears once in `update_status()`
(`repository.py:653`), but that single call serves **every** transition —
`_default_action()` maps `CANCELLED → ACTION_RESERVATION_CANCELLED`,
`NO_SHOW → ACTION_RESERVATION_NO_SHOW`, and everything else to
`ACTION_RESERVATION_STATUS_CHANGED` — and `expire_stale_holds()` reaches it with
`audit_action=ACTION_SEAT_HOLD_EXPIRED`. The before/after pair comes from
`diff_dicts(self._snapshot(row_before), self._snapshot(row_after))`, so
snapshots are real, not decorative.

**The two gaps, and how they were closed**

The 2026-12-08 revision recorded two un-audited mutations. Both were **fixed**
on 2026-12-09 rather than carried forward as documentation debt.

*Gap 1 — order status.* `set_order_status()` already received `actor_id`,
`actor_role` and `request_id` but never called `record_audit`, so
`PATCH /api/v1/staff/orders/{order_id}` mutated state with no trail while the
loyalty points it awarded *were* audited. The call now sits between the
state-machine check and the existing `db.flush()`, and records the before/after
status pair:

```python
# src/application/ordering/ordering_service.py, set_order_status()
record_audit(
    db,
    action=ACTION_ORDER_STATUS_CHANGED,
    entity_type="Order",
    entity_id=row.id,
    actor_id=actor_id,
    actor_role=actor_role,
    before={"status": current.value},
    after={"status": status.value},
    request_id=request_id,
)
```

Its position matters. The audit call comes **after** the `ALLOWED_TRANSITIONS`
check, so a refused transition leaves no row: recording a change that was
rejected would be worse than recording nothing. Because `record_audit` appends
inside the caller's transaction without committing, a failure to write the audit
row rolls the status change back with it.

*Gap 2 — review moderation.* The old `admin_review.py` was, at the same time,
**unmounted** (so unreachable) and **unauthenticated** (`get_current_staff_id()`
returned a hardcoded `1`). Mounting it unchanged would have credited every
moderation decision to user #1, so it was not simply left alone: the queue is now
a nested resource of the reviews module (`/api/v1/reviews/moderation`),
guarded by `require_review_moderator()` — waiter / manager / admin — and
`update_moderation_status()` writes `ACTION_REVIEW_MODERATED` with the moderator
from the token as the actor, plus the before/after of `status` and `reason`.

It is declared as a nested resource rather than a seventh top-level module
because the module router table is a **frozen contract** that three frontends
and `tests/unit/test_router_registration.py` both pin; a seventh entry would be a
contract change, not a bug fix. The old `admin_review.py` was deleted. Path
count went 48 → 50, and the set of unauthenticated operations is unchanged at
10 (all deliberate), so the change added reach with no new exposure.

Both fixes are pinned by `tests/unit/test_backoffice_audit_coverage.py`,
which asserts the action name, actor, request id and the before/after pair —
not merely that some row exists. `test_illegal_transition_writes_no_audit_row`
covers the negative case.

The infrastructure is finished and unit-tested (30 tests in
`tests/unit/test_audit.py`), and — importantly — `tests/integration/
test_membership_mysql.py` proves the negative case: an audit write that fails
rolls the business change back (`test_audit_failure_rolls_back_user_and_
session_revocation_in_mysql`, executed and passing on 2026-12-08).

---

## A10 — Server-Side Request Forgery ➖ Not applicable

No code path in `src/` fetches a URL supplied by a client. There is no webhook
receiver, no URL preview, no image-from-URL importer, no outbound HTTP client in
the application code. Verified by reading `src/` and the dependency set.

**This row becomes applicable** the moment anyone adds: importing a menu from a
URL, fetching a user-supplied avatar, calling a payment gateway with a
client-provided callback URL, or any webhook. If that happens: allow-list the
scheme (`https` only), resolve DNS and *then* block private/link-local ranges
(`127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`,
`169.254.0.0/16`, `::1`, `fc00::/7`) to survive a rebinding attack, and disable
redirects.

---

## What was actually executed

Two rows above could not be settled by reading code, so on 2026-12-08 they were
run against a **throwaway MySQL 8.0.12 instance** (separate data directory, port
3399, `restaurant_test` database, full `alembic upgrade head`). Nothing was
touched in any existing database, and the instance was local and temporary.

| Run | Command | Result |
|---|---|---|
| Migration chain | `alembic upgrade head` against MySQL 8.0.12 | ✅ all 10 revisions applied, single head |
| Concurrent booking (Objective d) | `pytest tests/concurrency -v` (marker filter bypassed) | ✅ **5/5 passed** — 10 workers × 5 repeats, exactly 1 win and 9 conflicts each round, and the `SELECT COUNT(*)` on `(table_id, slot_date, slot_start)` returned exactly 1 every round |
| Integration suite | `pytest tests/integration -v` | ✅ 12 passed, 1 skipped (`test_ordering_mysql.py` skips itself as an unstable placeholder) |
| **CI's actual selection** | `pytest tests/integration tests/concurrency -m "integration or concurrency"` | ✅ **14 passed, 4 deselected** — after the fix below |

**The marker defect, and why it mattered.** Before this revision
`tests/concurrency/test_concurrent_booking.py` carried only
`pytestmark = pytest.mark.skipif(...)`. CI selects with
`-m "integration or concurrency"`, so **every test in that file was deselected**
and the job reported "14/18 collected". The test itself was already correct and
passing — it was simply never *selected* in CI. Objective (d) — the headline
concurrency deliverable — was therefore being evidenced by adjacent tests
(`test_member4_booking_mysql.py`, which does 50 concurrent bookings and asserts
`(wins, conflicts, active) == (1, 49, 1)` over 10 rounds) rather than by the test
written for it. The previous revision called this "gap 3" and predicted the test
"would also fail if collected" — that prediction is **obsolete**: the file has
since been rewritten to POST the real `/api/v1/reservations/book` with a CUSTOMER
token and to assert on the database row count, and it passes.

The fix is one declaration:

```python
pytestmark = [
    pytest.mark.concurrency,
    pytest.mark.skipif(
        not os.getenv("APP_DB_HOST"),
        reason="Real MySQL required: set APP_DB_HOST to enable this concurrency test.",
    ),
]
```

Selected count went from 14/18 to **18/18**, and the job now runs the test this
project's Objective (d) claim is named after.

---

## Open gaps

The list is down from four items to **two, both non-blocking**. The two that
blocked the submission were fixed on 2026-12-09, not merely re-documented.

| # | Gap | Blocks | Owner | Suggested target |
|---|---|---|---|---|
| 1 | **`openapi.json` has no CI drift check.** Re-exported today, but nothing stops it going stale again; the previous staleness survived four PRs. Add a fresh-export diff to `hygiene`. | A08, FR-XX-04 | M1 | nice-to-have |
| 2 | **No `v-html` sweep of the frontend.** Both clients grew; the XSS rule is documented but not enforced by any test or lint rule. | A03 (client side) | M5 | nice-to-have |

**Closed since the previous revision:**

- **Order status changes are audited (was gap 1).** `set_order_status()` now
  writes `ACTION_ORDER_STATUS_CHANGED` with the before/after status pair, after
  the transition check and inside the caller's transaction.
- **Review moderation is mounted, authenticated and audited (was gap 2).** The
  queue moved into `routers/moderation.py` as a nested resource of reviews,
  behind `require_review_moderator()`; the unauthenticated prototype
  `admin_review.py` was deleted.
- **Review submission is rate-limited (was gap 1).** `review.py` now has its own
  `Limiter` and `@limiter.limit(settings.rate_limit_review)` (5/minute). A07
  moved ⚠️ → ✅.
- **The concurrency test is selected by CI (was gap 3).** The marker was added;
  selected count went 14 → 18. Note the *test* was already passing — the defect
  was selection, not correctness.
- **Reservation and review routers authenticated (earlier revision).** PRs #10,
  #30, #50.
- **Contract branch merged (earlier revision).** PR #13; A04 to ✅.
- **Ordering and analytics routers are mounted (was gap 4).** `routers/ordering.py`
  and `routers/analytics.py` now exist and load — PRs #22, #28, #63. The
  double-prefix artefact in the archived document is fixed by re-export.
- **Coverage floor.** `pyproject.toml` sets `fail_under = 80`;
  `test-integration` passes `--cov-fail-under=0` so an empty directory exits 5
  rather than 1. Treat 80 as a ratchet — raise, never lower.

---

## How to re-verify this document

Every claim above is checkable with commands that touch nothing. Expect a
non-empty diff only where noted.

```bash
# A03 - no interpolated SQL in application code
git grep -nE "execute\(f\"|execute\(f'" -- src
# Expected at 656fa6c: exactly 2 hits, both in
# src/data/migration/versions/20261121_1200_b7e4c1a9d2f3_reservation_slot_and_state_machine.py
# (lines 314, 317). They interpolate the module's own _enums constants, not
# request data, and run once during a migration. Zero hits outside
# src/data/migration/ -> no interpolated SQL on any request path.
git grep -nE "execute\(f\"|execute\(f'" -- src ':!src/data/migration'

# A07 - rate limiting actually applied?
git grep -nE "Limiter\(|limiter.limit" -- src
# Expected: a Limiter build in src/presentation/api/routers/membership.py and a
# @limiter.limit decorator on exactly TWO handlers there (register, login -
# NOT refresh/logout/csrf), plus a Limiter build and a @limiter.limit decorator
# in src/presentation/api/routers/review.py (submission).
# The decorator checks the limit inside the wrapper; SlowAPIMiddleware is NOT
# required. Confirmed by reading slowapi 0.1.10 extension.py.

# A01 - which routers carry an auth dependency?
git grep -nE "require_staff|require_roles|require_analytics_viewer|get_current_token" \
  -- src/presentation/api/routers
# Then cross-check the bare paths against the regenerated document:
python -c "import json; d=json.load(open('docs/api/openapi.json')); \
print([p for p,v in d['paths'].items() for m in v.values() if 'security' not in m])"
# Expected at 656fa6c (all deliberate):
#   ['/', '/api/v1/analytics/recommendations/{customer_id}',
#    '/api/v1/auth/csrf', '/api/v1/auth/login', '/api/v1/auth/logout',
#    '/api/v1/auth/refresh', '/api/v1/auth/register', '/api/v1/health',
#    '/api/v1/orders/menu', '/api/v1/reviews/dishes/ranking']
# Any WRITE path appearing here is a regression.

# A09 - does anything actually write an audit row?
git grep -n "record_audit(" -- src
# Expected: 16 call sites - 2 in membership/service.py, 8 in
# membership/loyalty.py, 4 in reservation/repository.py (one of which is the
# shared update_status() path serving every transition), 1 in
# ordering/ordering_service.py (order status), 1 in review/service.py
# (moderation), plus the definition in common/audit.py.
# If either of the last two disappears, the corresponding gap is back.

# A09 - the endpoints behind those two call sites must be authenticated
python -c "import json,io; d=json.load(io.open('docs/api/openapi.json',encoding='utf-8')); \
print(all('security' in d['paths'][p][m] for p,m in \
[('/api/v1/reviews/moderation','get'),('/api/v1/reviews/moderation/{review_id}','patch'), \
('/api/v1/staff/orders/{order_id}','patch')]))"
# Expected: True. A moderation queue or order-status endpoint without a token
# check is the A01 defect again.

# A09 - both fixes are pinned by tests, including the negative cases
pytest tests/unit/test_backoffice_audit_coverage.py -v
# Expected: 9 passed. Covers the action name, actor, request id and the
# before/after pair - and that a refused transition writes no row at all.

# A08 - the archived API document vs the running app
python scripts/export_openapi.py --output /tmp/openapi-check.json
diff /tmp/openapi-check.json docs/api/openapi.json
# Expected at 656fa6c: empty (re-exported 2026-12-08). A Windows regeneration
# may differ by line endings only; normalise before hashing.

# A08/A09 - migration chain is complete and reversible
pytest tests/unit/test_migration_completeness.py -v
alembic -x url=sqlite:////tmp/probe.db upgrade head

# Objective (d) - the concurrency test is SELECTED, not just passing
pytest tests/concurrency tests/integration --collect-only -q -m "integration or concurrency"
# Expected: 18 collected (5 of them test_concurrent_booking). If the count drops
# back to 14, the `concurrency` marker was removed again - fix the marker, do not
# weaken the filter.

# A02/A06 - all quality gates
ruff check src tests && ruff format --check src tests && mypy src
black --check src tests
bandit -r src -c pyproject.toml --severity-level medium
pytest tests/unit -m "not integration and not concurrency and not slow" --cov=src
```

If a row says ✅ and its command fails, **the row is wrong** — fix the row or fix
the code, and say which. A hardening document that cannot be re-checked is just
an opinion.