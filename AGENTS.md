# AGENTS.md

Instructions for AI coding agents working in this project. This is the cross-tool
entry point. Codex, Google Antigravity, and OpenCode read `AGENTS.md`. Other
compatible tools do too. Claude Code reads `CLAUDE.md`, which imports this file,
so there is a single source of truth.

Claude Code, Codex, and every other AI tool must not add AI attribution to
commits or pull requests, including AI `Co-Authored-By` trailers or generated-by
signatures. Preserve genuine human attribution. See
[Commit and PR attribution](blueprint/context/ai-interaction.md#commit-and-pr-attribution)
for optional tool settings.

## What this is

Deal Marketplace: an invite-only marketplace for UK development and residential
property deals (consented sites, permitted development, short leases and
residential blocks). The operator publishes analysed deals, partners (sourcers) sell
them to their own investors with automatic attribution, and investors reserve
deals with a Stripe deposit for a 72-hour exclusive window.

Monorepo layout: `backend/` (FastAPI + SQLAlchemy async + Postgres) and
`frontend/` (Nuxt 4), run together with Docker Compose.

This project is built with the **AI Blueprint**, a workflow layer, not an
app skeleton. To start a new project, scaffold the app first in an empty folder
(create-next-app, Vite, etc.), then overlay these files on top. Never run a
framework scaffolder inside a directory that already holds the blueprint files
(`AGENTS.md`, `CLAUDE.md`, `.agents/`, `.claude/`, `blueprint/`); it fails
because the directory isn't empty.

The workflow is defined by the local skills and context files below.

## Proportional engineering

Build for established requirements, not hypothetical scale, threats, or future
flexibility. Reuse existing code, the standard library, native platform features,
and installed dependencies before adding machinery.

- Unknown scale or extensibility defaults to the smaller reversible design. Do
  not infer enterprise, multi-tenant, hostile-user, or compliance requirements.
- Derive trust and data-integrity boundaries from actual reachability: untrusted
  input, auth/session/ownership, shared persisted data, destructive operations,
  payments, secrets, and sensitive data.
- Ask only when an unknown materially changes behavior, architecture, persisted
  data, interoperability, a real security boundary, or cost. Otherwise choose the
  simplest repository-native implementation.
- Add an abstraction, dependency, service, configuration surface, compatibility
  layer, or security mechanism only for a current requirement.
- Simplicity never removes real trust-boundary validation, data-loss prevention,
  accessibility, explicit security requirements, configured tests, or project rules.
- Stack-specific template standards apply only when the project uses that stack.

## Read these when relevant

- `blueprint/config.json` - deterministic project workflow settings
- `blueprint/workflow.md` - workflow reference for configuration, skills, dashboard activity, and checks
- `blueprint/context/project-overview.md` - the project's source of truth
- `blueprint/context/coding-standards.md` - read before changing code
- `blueprint/context/ai-interaction.md` - read when running the Blueprint workflow
- `blueprint/context/current-feature.md` - the one feature or fix being built in this checkout

Reuse relevant context already loaded in the session. Claude Code imports only
this file; its Blueprint skills load the other files on demand.

## Workflow

Build one feature or fix at a time, behind review gates. The feature
loop is `/feature` -> `/implement` -> `/check` -> `/audit current` ->
`/complete`; approve the Feature spec before Implement. Each command is a local
skill at `.agents/skills/<skill>/SKILL.md` or `.claude/skills/<skill>/SKILL.md`
that carries its own instructions. Claude Code and Google Antigravity use slash
commands such as `/feature`, Codex uses `$feature`, and other tools can follow
the matching `SKILL.md` when asked.

Skills: `adopt`, `audit`, `blueprint-doctor`, `blueprint-status`, `brief`,
`check`, `ci`, `complete`, `debug`, `discovery`, `explore`, `feature`, `fix`,
`implement`, `onboard`, `overview`, `prototype`, and `tests`, plus the
explicit-only `autopilot` and `continuous`.

- Keep one active work item per checkout. Parallel work needs its own clone or
  Git worktree and branch; never replace another worker's active spec.
- `blueprint/config.json` can make review or verification stricter and tune
  local workflow settings. It never grants permission to commit, merge, push,
  deploy, publish, send, delete data, waive a failing check, or accept a finding.
- Never create or edit `blueprint/.state/run.json` directly. Tracked skills
  record dashboard activity through the managed helper.

## Commands

Run everything from the repo root with Docker Compose (Postgres, FastAPI, Nuxt, Mailpit):

- Dev stack: `docker compose up --build`
  - Frontend: http://localhost:3000
  - Backend: http://localhost:8000 (health: `/health`, API docs: `/docs`)
  - Mailpit (catches all outgoing email): http://localhost:8025
  - Postgres: `localhost:5433` (user/password/db `deal`)
- After changing frontend dependencies: `docker compose up --build -V` (renews the
  container's anonymous `node_modules` volume)
- Stop stack: `docker compose down`
- Deal photo uploads live in the `uploads` Docker volume (`/data/uploads` in the backend);
  `docker compose down -v` deletes them along with the database.
- Create the first operator: `docker compose exec backend python -m app.cli create-operator --email <email> --name <name>`

Stripe (test mode) for reservation deposits:

- Copy `.env.example` to `.env` (gitignored) and set `STRIPE_SECRET_KEY=sk_test_...`. Use test-mode keys only.
- For webhooks, run `stripe listen --forward-to localhost:8000/stripe/webhook` and set
  `STRIPE_WEBHOOK_SECRET` to the `whsec_...` it prints.
- Run `docker compose up -d backend` to load the new environment.
- Without keys, Reserve answers "Payments aren't set up yet" and no reservation is made.

Agent push (the Grok bot agents publish deals in):

- Set `AGENT_API_KEY` in `.env` to a long random value (for example `openssl rand -hex 32`), then
  run `docker compose up -d backend`. Without it, `POST /agent/deals` answers 503 `agents_not_configured`.
- Sample push (photo URLs must be public `http(s)` images; yield is optional):

  ```sh
  curl -X POST localhost:8000/agent/deals -H "X-API-Key: $AGENT_API_KEY" -H "content-type: application/json" \
    -d '{"title":"Mill Lane site","price_pence":25000000,"property_types":["Consented Sites"],"outcode":"M4",
         "analysis_summary":"...","source_reference":"TRELLO-123","photo_urls":["https://example.com/a.jpg"]}'
  ```

- Optional `pd_subtype` for Permitted Development deals: `shops-with-uppers`, `office-blocks` or
  `other-class-e` (display names such as "Office blocks" also work). Sending it without Permitted
  Development is a 422.
- Optional `analysis`: a structured multi-scenario analysis shown on the deal page. Values are display
  strings the analyst formats (the app never calculates with them); unknown keys are a 422:

  ```json
  {"scenarios":[{"name":"Refurb and sell","summary":"...","metrics":[{"label":"Total net cost","value":"£2.77m"}],
    "inputs":[{"label":"Build cost","value":"£170 / sq ft"}],"assumptions":["..."],"risks":["..."],
    "comps":{"columns":["Address","Price"],"rows":[["29 The Mint","£247,500"]]}}]}
  ```

  Limits: 1-10 scenarios; `name` 1-100 chars, `summary` up to 2,000; up to 30 each of metrics, inputs
  (label 1-80, value 1-120 chars), assumptions and risks (1-500 chars each); comps up to 10 columns
  (1-40 chars) and 50 rows, each with exactly one cell per column (up to 200 chars).
- Optional prose (feature 20), plain text with line breaks kept (no markdown or HTML): per scenario
  `narrative`, `exit_logic` and `methodology`, plus top-level `notes` beside `scenarios`; each up to 5,000
  chars. The deal page shows it, and `GET /deals/{id}/analysis.pdf` builds a PDF of the deal and its
  analysis on demand for anyone who can see the deal (agents don't generate PDFs).
- Answers 201 `{deal_id, url}`; 409 `duplicate_source_reference` with the existing `deal_id`;
  422 `photo_failed` with the failing `index`, `url` and `reason` (nothing is created).

Frontend (`frontend/`, npm, run inside the folder or the `frontend` container):

- Dev server: `npm run dev`
- Build: `npm run build`
- Preview production build: `npm run preview`
- Static generate: `npm run generate`

Backend (`backend/`, pip with `requirements.txt`):

- Dev server: `uvicorn app.main:app --reload --port 8000`
- Migrations run automatically when the Compose backend starts.
  - Apply: `docker compose exec backend alembic upgrade head`
  - New revision: `docker compose exec backend alembic revision --autogenerate -m "<message>"`

- Test (backend, pytest): `docker compose exec backend pytest`
  - Focused: `docker compose exec backend pytest tests/test_invite_status.py -q`
  - API tests only: `docker compose exec backend pytest tests/api -q`. They use a separate
    `deal_test` database on the Compose Postgres, created and migrated automatically on
    first run, and never touch the dev `deal` database.
  - New backend dependencies need an image rebuild: `docker compose up --build backend`

The backend test command is the test gate for logic-bearing steps. The frontend
has no unit test runner yet. No lint, format, or typecheck commands are
configured for either app.

Testing is opt-in. If this project does not already have a unit test runner, run
`/tests` or `$tests` to add one and update this section with the real test
commands.

Browser testing is also opt-in. Run `/tests browser` or `$tests browser` to add
or normalize a browser harness and document its exact command as `Browser
tests`. Check and Continuous Mode can then reuse it without installing tooling
mid-feature.
