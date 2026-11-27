# Feature: Project scaffolding & auth skeleton

**From build-plan:** feature 1
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/project-scaffolding-auth-skeleton`

## Goal

Give the platform its first real slice: invite-only accounts with roles (operator, partner, investor) and passwordless magic-link sign-in. Every later feature depends on a trusted, server-side notion of "who is signed in and what role they have."

The Docker scaffold already exists. "Scaffolding" here means only the missing foundations this feature needs: settings, database session, Alembic, email transport, Tailwind, and the Nuxt 4 `app/` layout.

## In scope

- Backend foundations: env-driven settings, async SQLAlchemy engine/session, Alembic (async) with the first migration, run automatically on backend start in Compose.
- Models: `User`, `Invite`, `LoginToken`, `Session`.
- Magic-link sign-in: request link by email, verify link, sign out, current user.
- Invites: operator invites partners or investors; partners invite investors only. Invites are emailed, single-use, expire after 7 days. Acceptance creates the account and signs the user in.
- CLI to create the first operator.
- Email via SMTP (stdlib `smtplib`), with a Mailpit container in Compose for local delivery.
- Frontend: consolidate into Nuxt 4 `frontend/app/`, add Tailwind via `@nuxtjs/tailwindcss`, pages for sign-in, link verification, invite acceptance, invite management, and a signed-in home placeholder.

## Out of scope

- PartnerProfile (slug, tags, geography), landing pages `/s/{slug}`, attribution cookies and attribution records (features 3 and 4). `invited_by_id` is recorded only.
- Partner invite link, QR code, share sheet, invite activity (feature 7). Partners here can only send an emailed invite to a named address.
- Deals and catalogue (feature 2).
- Passwords, social login, account deactivation, role changes, profile editing, invite revocation or resend.
- Rate limiting (trusted, invite-only users at low scale).
- Production deployment and a real SMTP provider account.
- Unit test runner (none configured; see Testing).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Backend foundations** - Add `app/config.py` (pydantic-settings), `app/db.py` (async engine, `async_sessionmaker`, `get_session` dependency, declarative `Base`), and initialise Alembic with the async template (`backend/alembic.ini`, `backend/alembic/env.py` reading `DATABASE_URL` from settings and `Base.metadata`). Change the Compose backend command to `sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"`. *Done when:* `docker compose up --build` starts the backend, `alembic upgrade head` runs with no error (empty history is fine), and `curl localhost:8000/health` returns `{"status":"ok"}`.
- [x] **Step 2 - Auth models and migration** - Add `app/models.py` with `User`, `Invite`, `LoginToken`, `Session` per Data / contracts, and an Alembic revision creating them. *Done when:* the backend starts, the migration applies, and `docker compose exec db psql -U deal -c '\dt'` lists `users`, `invites`, `login_tokens`, `sessions`, `alembic_version`.
- [x] **Step 3 - Email transport and operator CLI** - Add a `mailpit` service (`axllent/mailpit`, ports `8025` UI and `1025` SMTP) and SMTP env vars to Compose. Add `app/email.py` with `send_email(to, subject, body)` using `smtplib` (plain text, optional STARTTLS and login from settings), called through `run_in_threadpool`. Add `app/cli.py`: `python -m app.cli create-operator --email <e> --name <n>`. *Done when:* `docker compose exec backend python -m app.cli create-operator --email op@example.com --name Operator` creates one operator row, a second run exits non-zero with "user already exists", and a one-off `send_email` call shows up in Mailpit at http://localhost:8025.
- [x] **Step 4 - Auth API** - Add `app/security.py` (token generation and SHA-256 hashing), `app/deps.py` (`get_current_user` from the session cookie, `require_roles(...)`), `app/schemas.py`, and `app/routers/auth.py` with `POST /auth/magic-link`, `POST /auth/verify`, `POST /auth/logout`, `GET /auth/me`. Register the router in `app/main.py`. *Done when:* with curl and a cookie jar, requesting a link for the operator email delivers an email to Mailpit; posting its token to `/auth/verify` returns the user and sets the `session` cookie; `/auth/me` returns 200 with it and 401 without; reusing the token returns 400; an unknown email still returns 202 and sends nothing; `/auth/logout` makes `/auth/me` return 401.
- [x] **Step 5 - Invites API** - Add `app/routers/invites.py` with `POST /invites`, `GET /invites`, `GET /invites/{token}`, `POST /invites/{token}/accept`, enforcing the role rules. Register it. *Done when:* via curl, the operator invites a partner and an investor (emails arrive in Mailpit); a partner can invite an investor but gets 403 for `role=partner`; an investor gets 403 for any invite; a duplicate pending invite or an existing user's email gets 409; accepting creates the user with the right role and `invited_by_id`, sets the session cookie, and a second accept returns 404.
- [x] **Step 6 - Frontend auth flow** - Move to Nuxt 4 `app/` layout (delete root `frontend/app.vue` and `frontend/pages/`; `app/app.vue` renders `<NuxtPage />`). Add `@nuxtjs/tailwindcss`, `runtimeConfig.public.apiBase` (default `http://localhost:8000`), and `ssr: false`. Add `app/composables/useAuth.ts`, `app/middleware/auth.global.ts`, and pages `/login`, `/auth/verify`, `/invite/[token]`, `/invites`, `/`. *Done when:* in a browser at http://localhost:3000, an anonymous visit to `/` redirects to `/login`; the operator signs in through the Mailpit link and lands on `/` showing their name and role; they send an investor invite from `/invites` and see it listed as pending; opening the invite link in a private window, entering a name, and accepting lands on `/` signed in as an investor; the investor visiting `/invites` is redirected to `/`; sign out returns to `/login`; `npm run build` succeeds in `frontend/`.
- [x] **Step 7 - Repair review findings F-01 and F-03** - In `backend/app/routers/invites.py`, raise a new 404 `HTTPException` at each invalid-invite site instead of re-raising a shared module instance (F-01). In the frontend, catch a failed sign-out on `/` and show the generic error in a `role="alert"` element, and make a non-401 failure of the session load show the generic error with a retry instead of Nuxt's error page (F-03). *Done when:* five invalid-invite 404s in a row leave a fresh exception each time (a shared instance would show a growing traceback); with the backend stopped, loading http://localhost:3000 shows "Something went wrong, please try again." with a Retry button, and clicking Sign out on `/` shows the same message; with the backend running again, Retry signs the page back in; `npm run build` succeeds.

## Files / areas

Backend (`backend/`):

- `requirements.txt` - add pinned `email-validator` (for Pydantic `EmailStr`)
- `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/0001_auth.py` - new
- `app/config.py`, `app/db.py`, `app/models.py`, `app/schemas.py`, `app/security.py`, `app/deps.py`, `app/email.py`, `app/cli.py` - new
- `app/routers/__init__.py`, `app/routers/auth.py`, `app/routers/invites.py` - new
- `app/main.py` - include routers; keep `/health` and CORS (origin from settings, credentials allowed)

Frontend (`frontend/`):

- `package.json`, `package-lock.json` - add `@nuxtjs/tailwindcss`
- `nuxt.config.ts` - module, `runtimeConfig.public.apiBase`, `ssr: false`
- `app/app.vue` - replace NuxtWelcome with `<NuxtPage />`
- `app/composables/useAuth.ts`, `app/middleware/auth.global.ts` - new
- `app/pages/index.vue`, `login.vue`, `auth/verify.vue`, `invite/[token].vue`, `invites.vue` - new
- `app.vue`, `pages/index.vue` at the frontend root - delete (ignored by Nuxt 4)

Root:

- `docker-compose.yml` - `mailpit` service; backend env vars and migrate-then-serve command
- `AGENTS.md` Commands - migration, CLI, and Mailpit URL
- `README.md` - Mailpit URL and the create-operator step in Quick start

## Data / contracts

### Settings (env vars)

| Var | Local value | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | existing | async Postgres URL |
| `FRONTEND_BASE_URL` | `http://localhost:3000` | builds links in emails; CORS origin |
| `SMTP_HOST` / `SMTP_PORT` | `mailpit` / `1025` | SMTP server |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | empty | login only when set |
| `SMTP_STARTTLS` | `false` | STARTTLS when true |
| `SMTP_FROM` | `Deal Marketplace <no-reply@localhost>` | sender |
| `COOKIE_SECURE` | `false` | `Secure` flag on the session cookie |

Secrets are never logged or returned.

### Tables

All ids are UUID v4 generated in Python. All timestamps are `timestamptz`, UTC. Emails are stored trimmed and lowercased.

- **users** - `id`, `email` (str 320, unique), `name` (str 100, not null), `role` (enum `operator|partner|investor`), `invited_by_id` (fk users, nullable; null for the CLI operator), `created_at`.
  - A user row exists only once active. Invite status lives in `invites`; this replaces the overview's `User.invite_status`.
- **invites** - `id`, `email`, `role` (enum, `partner|investor` only), `token_hash` (char 64, unique), `invited_by_id` (fk users, not null), `created_at`, `expires_at` (created + 7 days), `accepted_at` (nullable), `accepted_user_id` (fk users, nullable).
  - Status is derived, not stored: `accepted` if `accepted_at` is set, else `expired` if `expires_at <= now`, else `pending`.
- **login_tokens** - `id`, `user_id` (fk users), `token_hash` (char 64, unique), `created_at`, `expires_at` (created + 15 minutes), `used_at` (nullable).
- **sessions** - `id`, `user_id` (fk users), `token_hash` (char 64, unique), `created_at`, `expires_at` (created + 30 days).

### Tokens and session cookie

- Every secret (invite, login, session) is `secrets.token_urlsafe(32)`. Only its SHA-256 hex digest is stored, so a database read cannot be replayed as a link or session.
- Login-token and invite consumption is atomic and single-use: one `UPDATE ... SET used_at/accepted_at = now() WHERE token_hash = :h AND <unused> AND expires_at > now() RETURNING ...`, inside the same transaction as any user or session insert. Zero rows means invalid, expired, or used.
- The cookie is named `session`. It is `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` 30 days, and `Secure` from `COOKIE_SECURE`.
- Frontend (:3000) and backend (:8000) on localhost are same-site, so the frontend calls the API with `credentials: 'include'`. CORS keeps `allow_credentials=True` with the single `FRONTEND_BASE_URL` origin.
- `get_current_user` is the only trusted actor source. It reads the cookie, hashes it, and loads the unexpired session's user. Role and user id never come from the request body.

### API

Errors use FastAPI's `{"detail": "<code or message>"}`, and validation errors return 422.

| Method + path | Auth | Request | Success | Errors |
| --- | --- | --- | --- | --- |
| `POST /auth/magic-link` | none | `{email}` | `202 {"detail":"If that email has an account, a sign-in link is on its way."}` for any well-formed email | 422 |
| `POST /auth/verify` | none | `{token}` | `200 UserOut` + set cookie | `400 {"detail":"invalid_or_expired"}` |
| `POST /auth/logout` | cookie optional | - | `204`, session row deleted, cookie cleared | - |
| `GET /auth/me` | session | - | `200 UserOut` | 401 |
| `POST /invites` | operator, partner | `{email, role}` | `201 InviteOut`, email sent | 401; 403 (investor caller, partner inviting `partner`, any `role=operator` is 422); `409 {"detail":"user_exists"}` or `{"detail":"invite_pending"}`; `502 {"detail":"email_failed"}` (invite not persisted) |
| `GET /invites` | operator, partner | - | `200 [InviteOut]`, newest first. Operator sees all, partner sees only their own | 401, 403 |
| `GET /invites/{token}` | none | - | `200 {email, role, invited_by_name}` for a pending invite | `404 {"detail":"invalid_or_expired"}` |
| `POST /invites/{token}/accept` | none | `{name}` (trimmed, 1-100 chars) | `201 UserOut` + set cookie | `404 invalid_or_expired`; `409 user_exists` |

- `UserOut` = `{id, email, name, role}`.
- `InviteOut` = `{id, email, role, status, created_at, expires_at, invited_by: {id, name}}`. The token is never returned.
- `POST /auth/magic-link` creates a token and sends the email in a `BackgroundTasks` job only when an active user exists. The response is identical either way, so it does not reveal which emails have accounts. Send failures are logged, not returned.
- `POST /invites`: if sending fails, the invite is rolled back (flush, send, commit; on failure, roll back) and the API returns 502.

### Email content (plain text)

- Sign-in: subject "Your Deal Marketplace sign-in link", body has `{FRONTEND_BASE_URL}/auth/verify?token=<token>` and states the link expires in 15 minutes.
- Invite: subject "You're invited to Deal Marketplace", body names the inviter and role and has `{FRONTEND_BASE_URL}/invite/<token>`, valid 7 days.
- The verify link opens a frontend page that POSTs the token. A plain GET never consumes it, so email link scanners cannot burn tokens.

### Frontend routes

| Route | Access | Behaviour |
| --- | --- | --- |
| `/login` | public; a signed-in user is redirected to `/` | email field. On submit it shows the generic 202 message |
| `/auth/verify?token=` | public | posts the token. Success goes to `/`, failure shows "This link is invalid or has expired" with a link to `/login` |
| `/invite/[token]` | public | loads the invite preview, then takes a name and accepts, then goes to `/`. 404 shows the invalid-or-expired message; 409 shows "An account already exists for this email" with a link to `/login` |
| `/invites` | operator, partner; others redirected to `/` | form with email plus a role select (operator: partner or investor; partner: fixed to investor, no select). List of `InviteOut` with status badges |
| `/` | signed in | "Signed in as {name} ({role})", an Invites link for operator and partner, Sign out |

## Testing

No test command is configured in `AGENTS.md`, so `verification.logicTests: when-configured` adds no unit-test gate. Evidence for each step is the observable checks in its Done when: curl with a cookie jar, Mailpit, `psql`, the browser, and `npm run build`. Report exactly what was run.

This feature has real assertable logic: token expiry and single use, invite role rules, and status derivation. Running `/tests` (pytest) before `/implement` would turn those into a gate. That is the user's choice, not part of this spec.

## Notes for the AI

- Nuxt 4 `srcDir` is `frontend/app/`. Root-level `app.vue`/`pages/` are ignored, so put every new page under `app/pages/`.
- After adding the npm dependency, the Compose anonymous `/app/node_modules` volume keeps stale modules. Use `docker compose up --build -V` (or `docker compose build frontend && docker compose up -V`), and note this in AGENTS.md.
- `ssr: false` is a deliberate, reversible choice: auth state is cookie-based against a separate API origin, and nothing here needs SEO. Revisit if `/s/{slug}` later needs server rendering.
- Render all user-supplied text (names, emails) with Vue interpolation only, never `v-html`. Emails are plain text.
- Form a11y: every input has a `<label>`. Errors render in an element with `role="alert"` or `aria-live="polite"`, tied to the field with `aria-describedby`, and clear on next submit. Submit buttons disable while a request is in flight (loading state).
- Show empty states: `/invites` with no invites shows "No invites yet". On unexpected errors (network or 5xx), show "Something went wrong, please try again" and keep form input.
- smtplib is blocking. Call it via `starlette.concurrency.run_in_threadpool` or from a background task, never directly in an async handler.
- Keep TTLs as module constants in `app/security.py`, not settings.
- `backend/app/__pycache__/*.pyc` is tracked from the scaffold commit. Leave it alone (separate `/fix`), and don't commit new `.pyc` files.
- Update `AGENTS.md` Commands and `README.md` Quick start with: `docker compose exec backend python -m app.cli create-operator ...`, `docker compose exec backend alembic upgrade head` / `alembic revision --autogenerate -m ...`, and Mailpit at http://localhost:8025.
- Coding standards to follow: Pydantic schemas for all bodies, typed `Mapped[...]` models, `HTTPException` with accurate codes, `<script setup lang="ts">`, no `any`.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":16821,"specSha256":"24ef6911e59063d4d860517011a2e0a70f43dbf05f5df2b2e0fa68bb1876fbf5","branch":"refs/heads/feature/project-scaffolding-auth-skeleton","head":"68bea55520ace95109100a00ab4fef3ae3de0b9b","baseRef":"refs/heads/main","baseCommit":"2fe3cf1a7d9ff95ec42e2609bc78a157f9499c32","sourceTree":"2d179aee704a9d01fbee835f9e288d70b3c74d81","landing":"local-merge","absentOptional":[]} -->

## Findings

### 1/F-01 [P2] closed - Shared module-level HTTPException grows its traceback on every 404

**File:** backend/app/routers/invites.py:20
**Found:** 2026-11-27 by /audit independent (scope: current; lens: performance, quality)
**Why it matters:** `INVALID` is one exception instance, raised by `preview_invite` (line 112) and `accept_invite` (line 125). Each time Python re-raises that same instance, it adds to the instance's existing `__traceback__`. Every invalid or expired invite request therefore makes the chain longer and keeps the handler frames alive, along with their locals (`db` AsyncSession, `token`). Checked in the backend container: the traceback length went 2, 4, 6, 8, 10 over five raises. Memory grows with every 404 from these routes for as long as the process runs.
**Suggested fix:** Delete the module constant and raise a new `HTTPException(status_code=404, detail="invalid_or_expired")` at each site, or use a small helper that returns a new instance. No current requirement is lost.
**Resolution:** Fixed in spec Step 7. `_invalid()` builds a new 404 `HTTPException` at each raise site. In the container, five raises kept a traceback length of 1 each time, and five `GET /invites/nope` requests returned 404.
Closed 2026-11-27 by independent review (fresh subagent): `_invalid()` at backend/app/routers/invites.py:21 returns a new instance at both raise sites (lines 114, 127); no module-level exception remains. Repeated `GET /invites/nope` and `POST /invites/nope/accept` returned 404 each time. No new defect found in the repair.

### 1/F-03 [P3] closed - Frontend does not show the generic error for failed sign-out or failed session load

**File:** frontend/app/pages/index.vue:7
**Found:** 2026-11-27 by /audit independent (scope: current; lens: quality)
**Why it matters:** The spec asks for "Something went wrong, please try again" on network or 5xx errors. `signOut` has `try/finally` but no `catch`, so a failed `POST /auth/logout` becomes an unhandled rejection and the user sees no message. `useAuth().load()` (frontend/app/composables/useAuth.ts:20) rethrows every error except 401. When the API is unreachable, the global middleware stops navigation and Nuxt shows its error page instead of a friendly message.
**Suggested fix:** Catch the error in `signOut` and show `UNEXPECTED_ERROR` in a `role="alert"` element. In the middleware or `load()`, handle non-401 failures by showing the generic message instead of throwing.
**Resolution:** Fixed in spec Step 7. `signOut` catches the error and shows `UNEXPECTED_ERROR` in a `role="alert"` element. If `useAuth().load()` fails with anything other than a 401, it sets `loadFailed`, and `app.vue` then shows the generic message with a Retry button (`reloadNuxtApp`). Checked in Chrome with the backend stopped: Sign out showed the message, and loading `/invites` showed the message plus Retry. After restarting the backend, Retry brought back the signed-in `/invites` page.
Closed 2026-11-27 by independent review (fresh subagent): frontend/app/pages/index.vue:12 catches and renders `UNEXPECTED_ERROR` in `role="alert"` (line 43); frontend/app/composables/useAuth.ts:23 sets `loadFailed` for non-401 failures, the middleware returns without redirect, and frontend/app/app.vue:8 shows the message with Retry. Re-examined by code only (the backend was not stopped in this pass). No new defect found.

## Independent review

**Status:** passed
**Target commit:** 68bea55520ace95109100a00ab4fef3ae3de0b9b
**Base commit:** 2fe3cf1a7d9ff95ec42e2609bc78a157f9499c32
**Base ref:** main
**Spec hash:** 24ef6911e59063d4d860517011a2e0a70f43dbf05f5df2b2e0fa68bb1876fbf5
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-27T23:39:00Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-27T23:41:10Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `2fe3cf1a7d9ff95ec42e2609bc78a157f9499c32..68bea55520ace95109100a00ab4fef3ae3de0b9b` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD` / `git merge-base main HEAD` / `shasum -a 256 blueprint/context/current-feature.md` / `git status --porcelain --untracked-files=all`: pass (target, base, spec hash match; only review.md and findings.md differ)
- `git diff 2fe3cf1..68bea55` (full delta, 35 files, review/findings excluded): reviewed
- `curl` probes against the local backend (health, /auth/me, /auth/verify, /auth/magic-link incl. text/plain body, /invites role rules, invite preview/accept/second accept, logout): pass
- Magic-link flow via Mailpit API for operator and partner test sessions: pass
- `docker compose exec -T db psql -U deal -At -c "select email, role from users ..."` (read-only): pass
- Lint, typecheck, unit tests: unavailable (none configured)
- `npm run build`: not run (reviewer limited to writing review.md and findings.md)

### Evidence

- Verify reuse returned 400; `/auth/me` 401 without cookie and after logout; session cookie is HttpOnly.
- `role=operator` invite returned 422; duplicate pending 409 `invite_pending`; existing user 409 `user_exists`; partner inviting partner 403; partner list shows only own invites; investor gets 403 on list and create.
- Invite accept with blank name 422, valid accept 201 with trimmed name, second accept 404.
- JSON endpoints reject `text/plain` bodies with 422, so cross-origin simple-form CSRF does not reach handlers.
- F-01 and F-03 repairs re-examined in code and closed; magic-link timing measured at about 3.0 ms (existing) vs 1.8 ms (unknown) (F-05).

### Findings

- Closed: F-01 [P2], F-03 [P3]
- Open: F-04 [P3], F-05 [P3], F-06 [P3]
- Unverified: F-02 [P2]
- No P0 or P1 findings

### Remaining risk

- No lint, typecheck, or unit test commands are configured, so token expiry, single use, role rules, and status derivation have no automated regression coverage.
- `npm run build` was not run by the reviewer; frontend build success rests on the builder's evidence.
- Browser flows (F-03 backend-down behaviour, invite UI) were reviewed from code only and not exercised in a browser in this pass.
- F-02 (migration race on a fresh Postgres volume) is still unreproduced.
- Expired sessions and login tokens are never pruned; acceptable at current scale.
- Concurrent `POST /invites` for the same email can create two pending invites (no unique constraint); low impact for trusted users.

## Try it now

Run or do:

1. Open http://localhost:3000. You are redirected to `/login`.
2. Enter `op@example.com` and click **Email me a link**.
3. Open Mailpit at http://localhost:8025, open "Your Deal Marketplace sign-in link", and click the link.

Expected:

`/login` shows "If that email has an account, a sign-in link is on its way." The link lands on `/` showing "Signed in as **Operator** (operator)" with **Invites** and **Sign out** buttons.

This proves:

Magic-link sign-in works end to end in the browser for the CLI-created operator, through to a server-side session.
