# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-02 [P2] unverified - Backend runs migrations before Postgres is ready on a fresh stack

**File:** docker-compose.yml:31
**Found:** 2026-11-27 by /audit independent (scope: current; lens: quality)
**Why it matters:** The backend command now runs `alembic upgrade head` as soon as the container starts. `depends_on: db` waits only for the db container to start, not for Postgres to accept connections, and no restart policy is set. On an empty `postgres_data` volume (the first `docker compose up --build` on a new clone), initdb may still be running. In that case alembic gets connection refused, `sh -c` exits, and the backend container stays down. Not reproduced: the stack could not be restarted here and the volume is already initialised.
**Suggested fix:** Add a `pg_isready` healthcheck to `db` and set `depends_on: db: condition: service_healthy` for the backend (or add `restart: on-failure`). Confirm by bringing the stack up against an empty volume.
**Resolution:** Re-examined 2026-11-27 by independent review: docker-compose.yml:29-32 is unchanged (no healthcheck, no restart policy). Still not reproduced because a fresh volume could not be started here, so it stays unverified.

### F-04 [P3] open - Invite tokens are written to the uvicorn access log

**File:** backend/app/routers/invites.py:111
**Found:** 2026-11-27 by /audit independent (scope: current; lens: security)
**Why it matters:** The spec puts the invite secret in the URL path (`GET /invites/{token}`, `POST /invites/{token}/accept`). Uvicorn's default access log records full paths, so pending invite tokens show up in plaintext in `docker compose logs backend` (observed). Anyone who can read the logs could accept a pending invite and get its role, which weakens the "only the hash is stored" design. It is P3 because the stack is local-only today and the spec requires this path shape.
**Suggested fix:** Before any logs are shared or used in production, either filter token path segments out of the access log or move the token into the request body for preview and accept. This needs a spec decision because it changes the API contract.
**Resolution:** Re-examined 2026-11-27 by independent review: still present (backend/app/routers/invites.py:110 and 118 keep the token in the path). Still open.

### F-05 [P3] open - Magic-link response time reveals whether an account exists

**File:** backend/app/routers/auth.py:65
**Found:** 2026-11-27 by /audit independent (scope: current; lens: security)
**Why it matters:** The spec says the `POST /auth/magic-link` response "does not reveal which emails have accounts." The body and status are identical, but only the existing-user branch inserts a login token and commits before responding. Measured locally over six paired requests: existing email about 3.0 ms, unknown email about 1.8 ms, consistently. With no rate limiting (out of scope), the gap could be used to enumerate members. P3 because this is an invite-only platform at low scale and the gap is small over a real network.
**Suggested fix:** Move the user lookup, token insert, and commit into the background task (it then needs its own `SessionLocal()` session), so both branches return after the same work. Alternatively, record an explicit decision to accept the timing gap. No current requirement is lost.
**Resolution:**

### F-06 [P3] fixed - Success messages use aria-live regions that are inserted with v-if

**File:** frontend/app/pages/login.vue:53
**Found:** 2026-11-27 by /audit independent (scope: current; lens: quality)
**Why it matters:** The login confirmation (`login.vue:53`) and the "Invite sent" message (`frontend/app/pages/invites.vue:103`) put `aria-live="polite"` on an element that `v-if` creates together with its text. Many screen readers announce only changes inside a live region that already existed, so these confirmations may be silent. That weakens the spec's form a11y note. Errors use `role="alert"`, which is announced more reliably, so this affects only the success messages.
**Suggested fix:** Keep the live-region element always rendered (for example, a `<p aria-live="polite">` that is empty until the message is set) and change only its text. No current requirement is lost.
**Resolution:** Fixed in feature 6 (Adopt Nuxt UI). `login.vue` and `invites.vue` now keep an always-rendered `<p aria-live="polite">` whose text alone changes; verified in Chrome (login sent message, "Invite sent to ...").

### F-09 [P3] fixed - New deal pages repeat the aria-live-inserted-with-v-if pattern

**File:** frontend/app/pages/deals/[id]/edit.vue:140
**Found:** 2026-11-28 by /audit independent (scope: current; lens: quality)
**Why it matters:** The "Saved." confirmation (`edit.vue:140`), "Uploading..." (`edit.vue:131`), and the "Loading deal..." messages (`edit.vue:93`, `pages/deals/[id]/index.vue:44`) put `aria-live="polite"` on an element that `v-if` creates together with its text, so screen readers may not announce them. This is the same pattern as F-06, but in new files from this feature. The catalogue page does it correctly, with an always-rendered live `<section>` (`pages/deals/index.vue:114`).
**Suggested fix:** Keep one always-rendered live-region element per status message and change only its text, as `deals/index.vue` does. No current requirement is lost.
**Resolution:** Fixed in feature 6 (Adopt Nuxt UI). `deals/[id]/edit.vue` keeps always-rendered live regions for uploading and saved; loading messages no longer carry `aria-live`. The rule was applied app-wide: no `aria-live` element in `frontend/app` is rendered with `v-if`/`v-else`/`v-show`. Verified in Chrome (edit Saved, upload).

### F-12 [P3] open - Access-request response time reveals whether an email has an account

**File:** backend/app/routers/landing.py:57
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec says the 202 response "does not reveal who has an account". Status and body are identical, but only the no-account branch runs the insert and commit. Measured locally over 8 requests each: existing-user email about 2.4-3.0 ms, already-pending email about 3.3-4.1 ms. This is the same class as F-05, but on a new public, unauthenticated endpoint with no rate limiting (out of scope). It is P3 for the same reasons as F-05: invite-only, low scale, and a small gap over a real network.
**Suggested fix:** Run the same work in both branches (for example, always run the guarded insert as a single `INSERT ... SELECT ... WHERE NOT EXISTS (user)` statement and commit), or record an explicit decision to accept the gap along with F-05. No current requirement is lost.
**Resolution:**

### F-13 [P3] unverified - Concurrent partner invite acceptances with the same name can 500 on the slug unique constraint

**File:** backend/app/routers/invites.py:164
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `unique_slug` reads taken slugs and then inserts without a lock or retry. Two partners with names that slugify the same, accepting at the same moment, can both pick the same slug. The second commit then raises an unhandled `IntegrityError` (500). The transaction rolls back cleanly and the user can retry, so there is no data loss. Not reproduced: it needs a timed race.
**Suggested fix:** Catch `IntegrityError` on the accept commit and retry once with a fresh `unique_slug`, or accept the risk at current scale. No current requirement is lost.
**Resolution:**

### F-17 [P3] open - reservations.created_at has no server default, unlike the spec's data contract

**File:** backend/app/models.py:259
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's `reservations` table says `created_at` is `timestamptz` with `server default now()`. The model (`models.py:259`) and migration (`backend/alembic/versions/0005_reservations.py:25`) declare it `NOT NULL` with no default. Every other `created_at` in the models uses `_created_at()`. Today `reserve` always sets `created_at` from the database's `now()`, so behavior is correct. But any other insert path (a later feature, a seed, or manual SQL) fails with a NOT NULL error instead of getting the documented default. `alembic check` reports no drift only because model and migration agree with each other.
**Suggested fix:** Use `server_default=func.now()` on the column (or `_created_at()` if it fits), and add an `0006` revision that sets `server_default now()`. Alternatively, amend the spec's table to say `created_at` is always set in Python. No current requirement is lost.
**Resolution:**
