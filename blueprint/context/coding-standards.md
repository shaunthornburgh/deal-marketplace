# Coding Standards

> Tuned by `/onboard` to the scaffolded stack: Nuxt 4 frontend, FastAPI backend,
> PostgreSQL, Docker Compose. The project is a fresh scaffold, so several
> conventions are marked `> TODO` until the first features establish them.

## Repository layout

- `backend/` - FastAPI app (`backend/app/main.py` is the entry point)
- `frontend/` - Nuxt 4 app
- `docker-compose.yml` - local stack: `db` (Postgres 16), `backend`, `frontend`
- Keep the two apps independent: the frontend talks to the backend only over HTTP
  using the `NUXT_PUBLIC_API_BASE` runtime config value.

## Backend (Python / FastAPI)

- Python 3.12; dependencies pinned in `backend/requirements.txt` (pip). Add a
  dependency only when a current feature needs it, and pin it.
- Type-hint all function signatures. Use Pydantic models for every request and
  response body; never return raw ORM objects.
- Async throughout: `async def` route handlers, SQLAlchemy 2.0 async engine and
  sessions with `asyncpg`.
- Settings come from environment variables via `pydantic-settings`
  (`DATABASE_URL`, Stripe keys, scout-api URL). Never hardcode secrets.
- Group routes with `APIRouter` per domain once there is more than `/health`.
  > TODO: confirm module layout with the first feature (suggested:
  > `app/routers/`, `app/models/`, `app/schemas/`, `app/services/`, `app/db.py`).
- Naming: `snake_case` functions, variables, and modules; `PascalCase` classes;
  `SCREAMING_SNAKE_CASE` constants.

## Database

- PostgreSQL 16, accessed only through SQLAlchemy 2.0 (typed `Mapped[...]` models).
- Schema changes go through Alembic migrations; never create tables with
  `metadata.create_all` in app code.
  > TODO: Alembic is installed but not initialised. Initialise it (async template)
  > in the first feature that adds a model.
- Store money as integer pence (or `Numeric`), never floats. Fees (2% operator,
  1% partner) are computed server-side.

## Auth, ownership, and validation

- The backend is the trust boundary. Validate all input with Pydantic and enforce
  role (operator, partner, investor) and ownership checks server-side on every
  route; never trust a client-supplied user id, role, or price.
- Deal visibility rules (partner tags and geography) are applied in backend
  queries, not by hiding items in the frontend.
- Stripe webhooks must verify the signature and be idempotent.
  > TODO: auth approach is undecided (see project plan). Record it here once chosen.

## Error handling

- Raise `HTTPException` with an accurate status code and a short, user-safe
  `detail`; let FastAPI return validation errors as 422.
- Do not leak stack traces, SQL, or Stripe errors to clients; log them server-side.
- The frontend shows a friendly message for failed requests and keeps the user's
  input.

## Frontend (Nuxt 4 / Vue 3)

- Nuxt 4 with `npm` (`frontend/package-lock.json`). TypeScript in all `.vue` and
  `.ts` files (`<script setup lang="ts">`); avoid `any`.
- Composition API only, with `<script setup>`. Keep components focused.
- Nuxt 4 source lives in `frontend/app/` (the `srcDir`): `app/pages/`,
  `app/components/`, `app/composables/`, `app/layouts/`. Rely on Nuxt
  auto-imports and file-based routing.
  > TODO: the scaffold has a stray `frontend/app.vue` and `frontend/pages/` at the
  > root, which Nuxt 4 ignores; `frontend/app/app.vue` (NuxtWelcome) is what
  > renders. Consolidate into `frontend/app/` in the first frontend feature.
- Fetch data with `useFetch` / `$fetch` against the API base from
  `useRuntimeConfig().public.apiBase`. Wrap API calls in composables per domain.
- Define TypeScript types for API responses next to the composable that uses them.
- Naming: components `PascalCase.vue`, composables `useThing.ts`, pages
  kebab-case per route.

## Styling

- Light theme, clean and investor-focused, mobile-friendly (see project plan).
- Use `@nuxt/ui` v4: module in `nuxt.config.ts`, CSS entry importing Tailwind + Nuxt UI, wrap the app in `<UApp>`, and prefer Nuxt UI components (`UButton`, `UCard`, `UInput`, `USelect`, `UBadge`, etc.) over raw Tailwind markup. System fonts only (`ui.fonts: false`).
- Remove `@nuxtjs/tailwindcss` (Tailwind v3) when adopting Nuxt UI; Nuxt UI v4 brings its own Tailwind v4.
- No inline `style` attributes; prefer utility classes or `<style scoped>`.

## Testing

The blueprint installs no test runner; testing is opt-in at the project level,
because the overlay can't know your stack. Adding unit testing is an explicit
setup task the AI can do through the normal workflow, either as a build-plan item
or with `/tests`. The setup should choose the stack-native runner, wire the
scripts or commands, add a small example test, and update the Commands section
of `AGENTS.md`.

When `AGENTS.md` declares a `Verify` command, treat it as the umbrella automated
gate. It combines only the checks this project actually has, in this order when
available: typecheck, tests, then build. The command does not enable an absent
test runner or replace focused evidence. It gives local work and optional CI one
exact command to run. `/ci` owns Verify and CI setup. `/tests` adds the real test
command to Verify when it already exists, but never creates CI only because
testing was configured.

**The opt-in switch is one signal: a `test` command in the Commands section of
`AGENTS.md`.** Declare one and **tests become a gate for logic-bearing steps**,
not an optional extra; leave it out and the loop verifies logic with the evidence
it already uses (run it, a screenshot, the build). Adding the runner is itself a
deliberate step, never a silent mid-step install. This is the single definition
of the switch; the skills and `ai-interaction.md` only point back here.

- **What to test (the scope rule):** pure logic where a wrong answer is possible -
  parsers, formatters, validators, id/slug builders, service functions. These have
  assertable inputs and outputs and real edge cases (empty, missing, malformed).
- **What not to test:** UI components and integration surfaces that depend on a real
  browser or an external service (render routes, Stripe, email delivery). Verify those
  with a screenshot, the build, or a manual check, not brittle unit tests.
- **Database-backed API tests (expected for risky boundaries):** authorization and
  visibility rules, state machines, money-adjacent flows, and race guarantees get API
  tests in `backend/tests/api/` that use `httpx.AsyncClient` with `ASGITransport` against
  the separate `deal_test` database (see `tests/conftest.py` and `tests/factories.py`).
  Sign in with the `login` fixture rather than magic links, and stub outgoing email with
  `monkeypatch`. For races, prefer a deterministic lock-queue test (hold a row lock and
  queue requests behind it) over timing-based concurrency, which can miss the window.
  When a test guards a fixed bug, check it fails with the bug temporarily reintroduced.
- **The gate (when a runner is configured):** a build step that adds in-scope logic
  must ship a passing test in the same reviewable diff. The project's test command
  must be green before the step is approved, before any checkpoint commit, and
  before `/complete` merges. UI and integration-only steps are exempt and ride on
  screenshot plus build evidence.
- **When it's named:** the `/feature` spec's Testing section predicts the coverage,
  `/implement` writes the test with the step, and if a step surfaces logic the spec
  didn't foresee, add a focused test then.
- An empty suite should fail, not pass, so "no tests ran" never looks like "passed".
- Frontend test files live next to source files (for example `fees.test.ts`); backend tests live in `backend/tests/` (`test_*.py`).
- Run them via the project's test command (see Commands in `AGENTS.md`), not a
  hardcoded tool name.

Stack binding: the backend uses pytest (`backend/pytest.ini`, tests in
`backend/tests/test_*.py`, run with `docker compose exec backend pytest`). Prefer
testing pure functions directly; pass explicit datetimes (or build them from
`app.security.now()` offsets) for time-dependent logic such as expiry and the
72-hour reservation window. Most testable logic here (fees, attribution,
visibility rules, reservation state machine) lives in the backend. The frontend
has no runner yet; add Vitest when a feature brings real pure TypeScript logic.

## Browser Verification

For UI and integration behavior, prefer real browser evidence over reading the
code and assuming it works.

- Browser automation is separately opt-in through `/tests browser`. That setup
  reuses a compatible runner or prefers Playwright for supported projects, then
  documents the exact command as `Browser tests` in `AGENTS.md`.
- When `Browser tests` is declared, add focused coverage for stable behavioral
  done-whens when it is proportionate, and run the documented command during
  `/check`. Do not assume it proves visual fidelity, real authenticated-profile
  behavior, browser chrome, or another claim the test does not observe.
- If no Browser tests command is declared, do not add a runner silently in the
  middle of an unrelated feature. Use the available dev server, browser
  screenshots, build output, API output, or manual evidence instead.
- Browser tests are not part of the default Verify command or CI unless the user
  separately chooses that slower gate.
- Browser evidence is especially important for flows that click, type, submit,
  navigate, download files, render complex layouts, or depend on client-side
  state.

## Code Quality

- No commented-out code unless specified
- No unused imports or variables
- Keep functions under 50 lines when possible

## Comments

Write code that explains itself; comment only what the code cannot say.
Over-commenting is a common AI tell, so resist it.

- Comment the **why**, not the **what**. Delete any comment that restates the code.
- No banner/header blocks, section dividers, or step-by-step narration of obvious
  code. A file does not need a comment announcing each region.
- A comment earns its place only when it captures something the code can't: a
  non-obvious decision, a gotcha or workaround, why a value is what it is, or a
  link to a spec or issue.
- Prefer self-documenting names and small functions over explanatory comments.
- Keep doc comments minimal: a one-line purpose on an exported type or function is
  plenty; don't write JSDoc that just repeats the signature.
- When in doubt, leave the comment out.

## Writing

- No em dashes (U+2014) in generated content: docs, comments, commit messages,
  READMEs, specs. They read as AI-generated.
- Use a hyphen for `term - description` separators; rephrase prose with commas,
  parentheses, or a colon. Avoid en dashes and the ellipsis character too.
