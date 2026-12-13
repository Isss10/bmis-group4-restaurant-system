# Installation & Running Guide

**JC2001 BMIS Group 4 — Restaurant Reservation and Food-Ordering System**

This document gets the proof-of-concept running from a clean machine. Two paths
are provided: **Path A (Docker, recommended)** brings up the database and the API
in one command; **Path B (manual)** runs each component directly and is what you
need if you want to run the test suite or develop.

> **Status note (read before you trust every step).** The commands below are
> transcribed from the committed `deploy/docker/` files, `.env.example`,
> `README.md` and the CI workflow, so they match the repository as it stands.
> Every file and script they name has been checked to exist, and the parts that
> can be automated have been executed on a **clean, never-developed-on machine**:
> GitHub's ephemeral `ubuntu-latest` runners start empty on every job. See
> [Verification status](#verification-status) for exactly which steps that covers
> and which manual-only steps remain unexercised. If a step fails for you, the
> "Troubleshooting" section at the end covers the failures we anticipate.

**Prerequisites**

| Tool | Version | Needed for |
|---|---|---|
| Docker + Docker Compose | Docker 24+, Compose v2 | Path A |
| Python | **3.11** (the project requires `>=3.11,<3.13`) | Path B, tests |
| Node.js + npm | Node 20+ (CI uses 20) | the customer frontend (`frontend/`) |
| Node.js + pnpm | Node 22 (CI uses 22), pnpm 11.25.0 | the membership frontend (`src/presentation/membership/`) |
| Git | any recent | cloning |

Python **3.11** specifically: the project pins `requires-python = ">=3.11,<3.13"`,
and CI runs 3.11. 3.13/3.14 will fail to collect tests because a dependency
emits a deprecation warning that this project's `filterwarnings = ["error"]`
turns into a hard error (see Troubleshooting).

---

## Path A — Docker (recommended)

One command builds the API image and starts MySQL 8.0 beside it:

```bash
# from the repository root
docker compose -f deploy/docker/docker-compose.yml up --build
```

What this does:

1. Builds the API from `deploy/docker/Dockerfile` (multi-stage, runs as a
   non-root user).
2. Starts MySQL 8.0 with InnoDB, `utf8mb4`, and **READ COMMITTED** isolation set
   at the server level (the concurrency design depends on these).
3. Waits for MySQL to pass its healthcheck, then the API container runs
   `alembic upgrade head` (creating every table) followed by `uvicorn`.

**Endpoints once it is up:**

| URL | What |
|---|---|
| http://localhost:8000/health | Liveness probe — should return HTTP 200 |
| http://localhost:8000/docs | Interactive API documentation (Swagger UI) |
| http://localhost:8000/api/v1 | The API base path |
| localhost:3307 | MySQL (host port **3307**, mapped to the container's 3306, so it does not clash with a local MySQL) |

**Verify it is actually healthy:**

```bash
curl http://localhost:8000/health
# expect HTTP 200 with the service envelope {"code":0,"message":"ok",...}
```

**Stop the stack:**

```bash
docker compose -f deploy/docker/docker-compose.yml down       # keep the database
docker compose -f deploy/docker/docker-compose.yml down -v    # ALSO delete the database volume
```

**Optional database browser** (phpMyAdmin on http://localhost:8081):

```bash
docker compose -f deploy/docker/docker-compose.yml --profile tools up
```

> The compose file ships **development credentials only** (e.g.
> `local-dev-password`). They are placeholders for a throwaway local container and
> must never be reused in a real deployment.

---

## Path B — Manual (for development and testing)

### B1. Backend

```bash
# 1. Clone and enter the repository
git clone git@github.com:Isss10/bmis-group4-restaurant-system.git
cd bmis-group4-restaurant-system

# 2. Create a Python 3.11 virtual environment
python3.11 -m venv .venv
#    Windows PowerShell:  .\.venv\Scripts\Activate.ps1
#    macOS / Linux:       source .venv/bin/activate

# 3. Install dependencies (runtime + development/test tooling)
pip install -r requirements.txt -r requirements-dev.txt
```

> **Windows: if `pip install` appears to hang**, direct access to `pypi.org` can
> be very slow on some networks. Use a mirror:
> `pip install -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt -r requirements-dev.txt`

```bash
# 4. Create your environment file and set a real JWT secret
#    Windows PowerShell:  Copy-Item .env.example .env
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
#    paste the printed value into APP_JWT_SECRET_KEY in .env (it must be >= 32 chars)
```

You also need a MySQL 8.0 database to point at. Either run only the database from
Docker —

```bash
docker compose -f deploy/docker/docker-compose.yml up -d db
```

— and set `APP_DB_HOST=localhost`, `APP_DB_PORT=3307` in `.env`, or use your own
MySQL 8.0 instance. The database user, password and name in `.env` must match it.

```bash
# 5. Apply migrations (creates every table)
alembic upgrade head

# 6. Create the first administrator BEFORE opening public registration
python scripts/bootstrap_admin.py --email you@example.com
#    the password is read securely from the terminal, never a command-line argument

# 7. Run the API
uvicorn src.presentation.api.main:app --host 0.0.0.0 --port 8000 --reload
```

The API is now at http://localhost:8000 with docs at `/docs` and health at
`/health`.

### B2. Run the test suite

```bash
# unit tests (no database needed) with coverage
pytest tests/unit -m "not integration and not concurrency and not slow" --cov=src

# integration + concurrency tests need a REAL MySQL: set APP_DB_HOST (and the
# other APP_DB_* values) first, or they self-skip.
export APP_DB_HOST=localhost APP_DB_PORT=3307   # Windows: $env:APP_DB_HOST="localhost"
pytest tests/integration tests/concurrency -m "integration or concurrency"
```

CI additionally runs linting, formatting, static types and a security scan:

```bash
ruff check src tests
ruff format --check src tests
mypy src
bandit -r src -c pyproject.toml --severity-level medium
```

### B3. Frontends

There are two Vue 3 + Vite + TypeScript clients. Each is a separate project:

```bash
# Customer / ordering app — npm (committed package-lock.json)
cd frontend
npm install
npm run dev          # Vite dev server, http://localhost:5173

# Membership (auth) app — pnpm, a separate project on a separate port
cd ../src/presentation/membership
corepack enable && corepack prepare pnpm@11.25.0 --activate
pnpm install
pnpm dev             # binds 127.0.0.1; see the printed URL
```

The two clients deliberately use different package managers: `frontend/` has a
`package-lock.json` and `src/presentation/membership/` has a `pnpm-lock.yaml`
plus a `pnpm-workspace.yaml`, and its CI job pins pnpm 11.25.0. Running `npm
install` in the membership directory installs a dependency tree the lockfile does
not describe. To build static assets instead of running a dev server, use
`npm run build` in `frontend/` and `pnpm build` in the membership project.

The ports are fixed in each `vite.config.ts`: the customer app listens on 5173
and proxies both `/api` and `/membership/` to the API and the membership app
respectively, while the membership app listens on 5175 and proxies `/api` to
`127.0.0.1:8000`. Because both dev servers proxy, browser requests are same-origin
and the `APP_CORS_ORIGINS=http://localhost:5173` default is only needed if you
call the API directly from a page rather than through the proxy.

---

## Regenerating the API documentation

The committed `docs/api/openapi.json` is generated from the running app and must
be re-exported after any route change (requirement FR-XX-04):

```bash
APP_ENVIRONMENT=development APP_JWT_SECRET_KEY=<any 32+ char value> \
  python scripts/export_openapi.py --output docs/api/openapi.json
```

(On Windows PowerShell, set the two `$env:` variables first, then run the
`python scripts/export_openapi.py --output docs/api/openapi.json` line.)

> The committed file uses LF line endings; a regeneration on Windows may write
> CRLF and show as a whole-file diff. Normalise line endings before committing,
> or regenerate on Linux/CI.

---

## Verification status

This section records what has actually been executed, on what, and what has not.
It replaces the earlier blanket "not yet performed" note so that a reader can
tell which claims are observed and which are inferred.

**Evidence base.** Every job below ran on a GitHub-hosted `ubuntu-latest` runner,
which is provisioned empty for each run — no prior checkout, no cached Python
environment, no pre-existing database. On commit `e3e4934` (the merge of PR #90)
all ten checks passed: `CI passed`, `Unit tests`, `Integration & concurrency
tests`, `Security scan`, `Repo hygiene`, `Lint & types`, `Frontend (Vue 3)`,
`Model discovery`, `Docker build`, `membership-ui`.

| INSTALL.md step | Executed on a clean machine? | How |
|---|---|---|
| Clone + Python 3.11 venv + `pip install -r requirements.txt -r requirements-dev.txt` (B1 steps 1–3) | **Yes** | The `lint`, `security`, `test-unit` and `test-integration` jobs each create a fresh 3.11 interpreter and install both requirement files. `model-discovery` installs the runtime file only. |
| `alembic upgrade head` against an empty MySQL 8.0 (B1 step 5, and Path A step 3) | **Yes** | The `test-integration` job starts a `mysql:8.0` service container, applies the full chain from an empty schema, then runs `alembic downgrade base` and `alembic upgrade head` again to prove the chain is reversible. |
| The migration chain produces every declared table | **Yes** | The same job asserts `audit_logs`, `reservations`, `reviews`, `review_moderation`, `dish_rating_stats` all exist after migrating, so a model without a migration fails the build. |
| Database/API integration behaviour (B2 second command) | **Yes** | The committed tree collects 28 cases under that filter (18 integration + 10 concurrency) and all of them run against the real MySQL 8, not SQLite. |
| `ruff check` / `ruff format --check` / `mypy src` / `bandit` (B2 tail) | **Yes** | `Lint & types` and `Security scan` jobs. |
| Vue frontends: dependency install + production build (B3) | **Yes** | `Frontend (Vue 3)` runs `npm ci` and `npm run build` in `frontend/`; `membership-ui` runs `pnpm install --frozen-lockfile` and `pnpm build` in `src/presentation/membership/` under Node 22. |
| `docker build -f deploy/docker/Dockerfile` (Path A step 1) | **Yes** | `Docker build` job. |
| The built API container boots and answers `/health` with HTTP 200 (Path A step 3, "Verify it is actually healthy") | **Yes** | The same job runs the image with a throwaway secret and polls `/health` until it returns 200, then fails the build if the container never becomes healthy. |
| `docker compose -f deploy/docker/docker-compose.yml up --build` — the **whole two-service stack with the healthcheck gate** (Path A) | **No — not exercised** | CI builds the image and boots it standalone; it does not bring up MySQL via compose and let the API wait on the healthcheck. The compose file itself is unmodified from the version a reviewer will clone. |
| `.env` creation and hand-setting `APP_JWT_SECRET_KEY` (B1 step 4) | **No — not exercised** | CI supplies the same settings as plain environment variables, which take precedence over `env_file=".env"` in `src/common/config.py`. The settings themselves are exercised; the `.env` file branch of the loader is not. |
| `python scripts/bootstrap_admin.py --email ...` (B1 step 6) | **Partly** | `tests/unit/test_bootstrap_admin.py` drives the script end-to-end through its real `getpass` prompt against a migrated SQLite database: it covers the happy path (the created admin can then log in), a rejected weak password, and a cancelled prompt. What no run covers is a human typing at a real terminal, and it has never been executed against MySQL rather than SQLite. |
| `uvicorn ... --reload` (B1 step 7), `npm run dev` dev servers (B3) | **No — not exercised** | These are long-running interactive processes; CI builds the same code into a container or static bundle instead. |
| `--profile tools` phpMyAdmin on port 8081 (Path A) | **No — not exercised** | Optional convenience service, not part of the graded run path. |

**What this means for the reader.** Path B's backend path, the migration chain
and its rollback, the API's behaviour against real MySQL, both frontend builds
and the API container's own startup have all been executed on machines that never
saw this project before, so they are reproducible claims. What remains genuinely
unverified is the *compose orchestration* of Path A (two services, the
`service_healthy` gate and the `alembic upgrade head && uvicorn` command), the
`.env`-file branch of the settings loader, the Vite dev servers, and the optional
phpMyAdmin profile. Those are the places to look first if your run diverges —
nothing in the list is expected to fail, but they are inference, not observation.
`bootstrap_admin.py` sits in between: its logic is tested, its behaviour against
MySQL is not.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `pytest` fails immediately with an `INTERNALERROR` or a `DeprecationWarning` turned into an error during collection | You are on Python 3.13/3.14, not 3.11. A dependency emits a deprecation warning that `filterwarnings = ["error"]` escalates. | Use a **Python 3.11** virtual environment. |
| `OperationalError: no such table: ...` | Migrations were not applied. | Run `alembic upgrade head`. The Docker path does this automatically on container start. |
| `alembic` reports **multiple heads** | Two migrations share a revision number (this has happened on this project). | Check `src/data/migration/versions/`; renumber the later one and re-run. |
| `InsecureKeyLengthWarning` escalated to an error in `test_security.py` | `APP_JWT_SECRET_KEY` is shorter than 32 bytes. | Set a strong secret: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| API container starts but every request 500s | The database was not ready, or `.env` points at the wrong host/port/user. | In Docker the API waits for the DB healthcheck; manually, confirm `APP_DB_*` match your MySQL. |
| `pip install` hangs on Windows | Slow direct access to `pypi.org`. | Use the Aliyun mirror (see B1). |
| Port already in use (8000 / 3307 / 5173 / 8081) | Another service holds the port. | Change the host-side port in `docker-compose.yml`, or stop the conflicting service. |

---

## What "installed and running" means for this PoC

A successful install gives you: a MySQL 8.0 database with all tables created by
the migration chain; the FastAPI application serving `/health` (200),
`/docs` and the `/api/v1/*` endpoints; at least one administrator account; and
the two Vue frontends able to reach the API. See the user manual under
`docs/user-manual/` for how to exercise each module once the stack is up.

> **Known limitations of the current build** (tracked, not install blockers).
> All six module routers are wired into the running application — ordering,
> reservation, staff, review, membership/loyalty and analytics — and the committed
> `docs/api/openapi.json` documents 52 paths across them, so installing and
> starting the stack exposes every module. What is not uniform is depth of
> implementation. The recommender behind
> `/api/v1/analytics/recommendations/{customer_id}` ranks the top Bayesian-scored
> dishes and labels each result `Dish <id>` rather than resolving the real dish
> name, and the loyalty routes are mounted under
> `/api/v1/membership` alongside the auth routes rather than under a distinct
> top-level prefix. Treat these as scope-of-implementation limits: the endpoints
> answer correctly-shaped responses, they just do less than a production build
> would.
