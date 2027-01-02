# Feature: Structured multi-scenario analysis

**From build-plan:** feature 17
**Build attempt:** 1
**Status:** verified
**Branch:** feature/structured-multi-scenario-analysis

## Goal

Agents can send an analyst-produced, multi-scenario analysis with a deal (for example refurb and sell, planning gain and sell, develop and keep). The app stores it on the deal and the deal page shows each scenario's metrics, inputs, assumptions, risks and comps. `analysis_summary` stays as it is and remains the only analysis for deals without one.

## In scope

- A nullable `analysis` jsonb column on `deals` (migration `0013`). Existing deals keep it empty; there is no backfill.
- A strict, validated analysis schema made of **label/value rows with display strings**. Agents format values themselves (for example "£2.77m", "5.75%"), and the app never calculates with them.
- `POST /agent/deals` accepts an optional `analysis` object. It is validated, then stored as sent (after normalisation).
- `GET /deals/{id}` returns `analysis` (the object or `null`) to anyone who can already see the deal: the operator, and partners and investors it is visible to. Visibility rules are unchanged.
- The deal page shows a "Scenarios" section when `analysis` is present: one scenario as a card, or tabs when there are several. The existing "Analysis summary" section stays above it, unchanged, in both cases.
- Docs: the agent push section in AGENTS.md documents `analysis` with a short example.

## Out of scope

- Re-analysis (feature 15). When it's built, it returns this same object; nothing of 15 is built here.
- Operator editing of the analysis. `DealIn` and `DealPatch` don't accept it (they already forbid unknown fields), so operator saves leave it untouched.
- Returning `analysis` from `GET /deals` (list), `POST /deals` or `PATCH /deals/{id}`. Only the detail endpoint carries it, to keep catalogue responses small.
- Interactive sliders, recalculation, sorting or filtering by analysis values.
- Updating an existing deal's analysis through a repeat push: a duplicate `source_reference` still answers 409 and changes nothing.
- `AnalysisVersion` history.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then present one final review packet. Checkpoint commits are disabled. The independent review is required (this adds a migration and new untrusted agent input), so after Verify passes `/implement` will ask for approval of one review checkpoint commit. `/complete` creates the final feature commit.

## Build steps

- [x] **Step 1: Schema and storage.** Add `DealAnalysis` and its parts to `backend/app/schemas.py` (contract below), `Deal.analysis` (`JSONB`, nullable) in `backend/app/models.py`, and migration `backend/alembic/versions/0013_deal_analysis.py` (add and drop the column).
  **Done when:** focused tests in `backend/tests/test_deal_analysis.py` pass, covering a full valid analysis, stripping, every limit, empty labels, ragged comps rows, unknown keys and an empty scenario list. The migration downgrades and re-applies on `deal_test`, and `alembic check` reports no new operations.
- [x] **Step 2: Agent push and detail API.** Add `analysis: DealAnalysis | None = None` to `AgentDealIn`; `push_deal` stores `payload.analysis.model_dump()` or `None`. Add `DealDetailOut(DealOut)` with `analysis: DealAnalysis | None`, and use it as the `response_model` of `GET /deals/{deal_id}` only.
  **Done when:** API tests in `backend/tests/api/test_deal_analysis_api.py` pass:
  - a push with an analysis returns 201 and the detail shows it exactly (after normalisation);
  - a push without one gives `"analysis": null`;
  - an invalid analysis answers 422 with the `loc` pointing inside `analysis`, and creates no deal;
  - the list response has no `analysis` key;
  - a partner and an investor who can see the deal get the analysis, and a deal they can't see is still 404;
  - an operator `PATCH` with `analysis` is a 422, and an ordinary `PATCH` keeps the stored analysis.
- [x] **Step 3: Deal page scenarios.** Add the `DealAnalysis` types to `frontend/app/composables/useDeals.ts` and a `DealScenarios.vue` component rendered from `frontend/app/pages/deals/[id]/index.vue` when `deal.analysis` is set.
  **Done when:** `npm run build` passes, and in Chrome, as the operator, a test agent deal shows:
  - two scenarios as tabs, and a one-scenario deal as a single card;
  - metrics, inputs, assumptions, risks and a comps table, with empty parts omitted;
  - a deal without an analysis looking unchanged;
  - no sideways page scroll at 390px (the comps table scrolls inside its own container);
  - text contrast of at least 4.5:1 in light and dark, and no console errors.
  As a partner who can see the deal, the same scenarios appear. The test deals are deleted afterwards.
- [x] **Step 4: Docs.** Document `analysis` in the AGENTS.md agent push section, with a minimal example and a note that values are display strings.
  **Done when:** the section matches the contract below, and the sample curl with a valid analysis returns 201.

## Files / areas

- `backend/app/schemas.py` (`DealAnalysis` types, `AgentDealIn`, `DealDetailOut`)
- `backend/app/models.py` (`Deal.analysis`)
- `backend/alembic/versions/0013_deal_analysis.py` (new)
- `backend/app/routers/agent.py` (`push_deal`)
- `backend/app/routers/deals.py` (`get_deal`, detail output)
- `backend/tests/test_deal_analysis.py`, `backend/tests/api/test_deal_analysis_api.py` (new)
- `frontend/app/composables/useDeals.ts`, `frontend/app/components/DealScenarios.vue` (new), `frontend/app/pages/deals/[id]/index.vue`
- `AGENTS.md`

## Data / contracts

**Stored:** `deals.analysis jsonb NULL`. It holds the exact `DealAnalysis.model_dump()` output, or `NULL`.

**`DealAnalysis`.** Every model uses `extra: "forbid"`, and every string is whitespace-stripped.

| Part | Type | Limits |
|---|---|---|
| `scenarios` | list of `Scenario` | 1-10 |
| `Scenario.name` | str | 1-100 chars, required |
| `Scenario.summary` | str | 0-2,000 chars, default `""` |
| `Scenario.metrics` | list of `Row` | 0-30, default `[]` |
| `Scenario.inputs` | list of `Row` | 0-30, default `[]` |
| `Scenario.assumptions` | list of str | 0-30 items, each 1-500 chars, default `[]` |
| `Scenario.risks` | list of str | 0-30 items, each 1-500 chars, default `[]` |
| `Scenario.comps` | `Comps` or null | default `null` |
| `Row.label` | str | 1-80 chars |
| `Row.value` | str | 1-120 chars |
| `Comps.columns` | list of str | 1-10 items, each 1-40 chars |
| `Comps.rows` | list of list of str | 0-50 rows, each exactly `len(columns)` cells, each 0-200 chars |

Example:

```json
{"scenarios": [{"name": "Refurb and sell", "summary": "Convert the uppers to 19 flats.",
  "metrics": [{"label": "Total net cost", "value": "£2.77m"}],
  "inputs": [{"label": "Build cost", "value": "£170 / sq ft"}],
  "assumptions": ["Shops sell for £450k"], "risks": ["GIA not yet known"],
  "comps": {"columns": ["Address", "Date", "Price"], "rows": [["29 The Mint", "Feb 2026", "£247,500"]]}}]}
```

**Agent push.**
- `analysis` is optional; absent or `null` stores `NULL`.
- An invalid analysis answers FastAPI's standard 422 with `detail[].loc` such as `["body","analysis","scenarios",0,"metrics",2,"value"]`. Nothing is created.
- The other responses are unchanged (201, 401, 409, 422 `photo_failed`, 503).

**Deal detail.** `GET /deals/{id}` returns `DealDetailOut`, which is `DealOut` plus `analysis` (object or `null`). All other endpoints are unchanged.

**Rendering (frontend):**
- **Safe text:** all analysis text is rendered with text interpolation. There is no `v-html` and no links, and long text wraps.
- **Section order:**
  - An optional `summary` paragraph comes first, as pre-line text.
  - **Key metrics** follows, as a grid of label/value cards.
  - **Inputs** is a definition list.
  - **Assumptions** and **Risks** are bullet lists.
  - **Comparables** is a table with a header row, inside a horizontally scrollable container.
- **Empty parts:** a part with no content is left out, heading included.
- **Headings:** the section has the heading "Scenarios". With several scenarios, each tab is labelled with the scenario's `name`; a single scenario uses the name as its card heading. The headings keep the page's existing `aria-labelledby` pattern.

## Testing

- **Backend:** `docker compose exec backend pytest` is the gate, with the focused files above while iterating. API tests run on `deal_test` only.
- **Dev database:** never run test code, fixtures or factories outside pytest; they would hit the dev `deal` database.
- **Frontend:** there's no unit runner. `npm run build`, plus the Chrome checks in Step 3, done through real agent pushes with the dev `AGENT_API_KEY`, which is never printed. The test deals are deleted afterwards.
- **Baseline:** pytest couldn't run while writing this spec because the backend container was stopped. The last recorded run, at feature 14's completion, was 381 passing.

## Notes for the AI

- Reuse the existing `Annotated`/`StringConstraints` patterns in `schemas.py`. Check the ragged comps rows with a `model_validator` on `Comps`.
- `DealDetailOut` subclasses `DealOut`, so the list and write endpoints don't change. Build it in `get_deal` from `to_deal_out(...)` plus `analysis=deal.analysis`, validating the stored dict through `DealAnalysis`.
- Reuse Nuxt UI (`UTabs`, `UCard`) and the page's existing `dl`/`tabular-nums` styles. The comps table can be a plain `<table>` with a `<caption>` (visually hidden is fine), inside an `overflow-x-auto` wrapper.
- Don't change `analysis_summary`, the DealForm, visibility rules or the list query.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9649,"specSha256":"c765b8557714b638d907e3cc5475210ea79aef728dbd3f76e29231ed6303ec05","branch":"refs/heads/feature/structured-multi-scenario-analysis","head":"77b4e5ef55be125a50dbaa95b3b018e3f0e94395","baseRef":"refs/heads/main","baseCommit":"dffe120be8bf392961996194275bb026f27647f4","sourceTree":"7f902e14b4cfbc6732fd7e93c9bac169e5a81580","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** 77b4e5ef55be125a50dbaa95b3b018e3f0e94395
**Base commit:** dffe120be8bf392961996194275bb026f27647f4
**Base ref:** main
**Spec hash:** c765b8557714b638d907e3cc5475210ea79aef728dbd3f76e29231ed6303ec05
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2027-01-02T10:33:07Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2027-01-02T10:40:00Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `dffe120be8bf392961996194275bb026f27647f4..77b4e5ef55be125a50dbaa95b3b018e3f0e94395` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`; `git merge-base main 77b4e5ef55be125a50dbaa95b3b018e3f0e94395`; `shasum -a 256 blueprint/context/current-feature.md`; `git status --porcelain --untracked-files=all`: pass (HEAD and merge base match the request, spec hash matches, only `blueprint/context/review.md` dirty)
- `docker compose exec -T backend pytest -q`: pass (412 passed, 2 warnings; both warnings are the pydantic `validate_default` notice that already existed at the base commit)
- `docker compose exec -T backend sh -c '<guarded deal_test URL> alembic downgrade 0012 && alembic upgrade head && alembic check'`: pass (0013 downgrades and re-applies on `deal_test` only; "No new upgrade operations detected")
- `docker compose exec -T frontend npm run build`: pass (client, server and Nitro built; only the usual cssnano/devSourcemap warnings)
- Check (`/check`): not run, not required by this request

### Evidence

- Whole delta reviewed, `dffe120..77b4e5e` (15 files): migration 0013, `Deal.analysis`, the `DealAnalysis` schema family, `AgentDealIn.analysis`, `push_deal`, `DealDetailOut`/`get_deal`, the two new test files, `DealScenario.vue`, `DealScenarios.vue`, `useDeals.ts`, `pages/deals/[id]/index.vue`, the AGENTS.md docs and the blueprint docs.
- Schema matches the spec's limits table: every model uses `extra: forbid`, strings are stripped, scenarios are limited to 1-10, rows/lists to 30, and comps to 1-10 columns and 50 rows, with a `model_validator` rejecting ragged rows (backend/app/schemas.py:134-177).
- Only the detail endpoint returns `analysis` (backend/app/routers/deals.py:134-145). List and write endpoints keep `DealOut`. `DealIn`/`DealPatch` still forbid the key, and the tests prove 422 on POST and PATCH and that an ordinary PATCH keeps the stored value.
- Visibility is unchanged: `get_deal` still goes through `get_visible_deal_or_404`. The API tests cover partner and investor access and a 404 on a hidden deal.
- Safe rendering: every analysis field is rendered with interpolation only. There is no `v-html` and there are no links in the new components. The edit page's `DealForm` builds the PATCH body field by field (frontend/app/components/DealForm.vue:17-24), so `analysis` is never sent back to the server.
- Agent input is behind the existing `X-API-Key` dependency. An invalid analysis gives a 422 before any deal insert or photo fetch, and a test asserts the deal count stays 0.
- AGENTS.md documents `analysis` with the contract's limits and a minimal example.

### Findings

- F-33 [P3] open - Comps scroll container is named with aria-labelledby on a role-less div (frontend/app/components/DealScenario.vue:49)

### Remaining risk

- The Chrome checks in spec Step 3 (tabs and single card, 390px overflow, contrast, console, partner view) and the Step 4 sample curl were not re-run: this reviewer was barred from the browser and from write endpoints. They rely on the builder's recorded evidence.
- `list_deals` uses `select(Deal)`, which loads the new `analysis` jsonb for every catalogue row even though it isn't returned. At current scale this doesn't matter; at much larger analysis sizes, a `deferred` column plus `undefer` in `get_deal` would avoid it (unverified, not profiled).
- `get_deal` re-validates the stored dict through `DealAnalysis`. If the schema is tightened later, or a row is edited by hand, that deal's detail would answer 500 until its data is migrated.
- No lint, typecheck or frontend unit-test command is configured, so the Vue components were checked by reading and by `npm run build` only.

## Try it now

Run or do:

1. Load the agent key: `set -a; . ./.env; set +a`
2. Push a deal with two scenarios: `POST /agent/deals` with `X-API-Key: $AGENT_API_KEY` and a body with `"source_reference":"TRY-17"` and `"analysis":{"scenarios":[{"name":"Develop and keep","metrics":[{"label":"Total net cost","value":"£2.77m"}],"risks":["GIA not yet known"],"comps":{"columns":["Address","Price"],"rows":[["29 The Mint","£247,500"]]}},{"name":"Refurb and sell","metrics":[{"label":"GDV","value":"£4.6m"}]}]}` (plus title, price_pence, property_types and outcode).
3. Signed in as `op@example.com` (link from Mailpit at http://localhost:8025), open the returned `url` and click the second tab.
4. Push again with `"source_reference":"TRY-17b"` and a metric whose `"value":""`.
5. Delete the deal from its page afterwards.

Expected:

Step 2 answers 201 with `deal_id` and `url`. Step 3 shows a "Scenarios" section with tabs "Develop and keep" and "Refurb and sell": the first shows the metric, the risk and a comparables table; the second only its GDV metric. Step 4 answers 422 with `loc` ending in `"metrics", 0, "value"`, and no deal is created.

This proves:

Agents can send a structured multi-scenario analysis that is validated before storage, and the deal page shows it as scenario tabs.
