# Feature: Property types update

**From build-plan:** feature 18
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/property-types-update`

## Goal

Replace the app's seven property types with the four starting types from the project plan, everywhere types are stored, validated, filtered and shown. The four types are Consented Sites, Permitted Development, Short Leases and Residential Blocks.

Existing data is not mapped from old to new:
- Each existing deal's old tags are replaced with one randomly chosen new type, so every deal stays tagged.
- Partner criteria lose any old type.

## In scope

- **Stored values:** lowercase slugs, matching the current convention.

  | Slug | Label |
  | --- | --- |
  | `consented-sites` | Consented Sites |
  | `permitted-development` | Permitted Development |
  | `short-leases` | Short Leases |
  | `residential-blocks` | Residential Blocks |

  The slug is what the database, API and filter URLs carry. The label is what every screen shows. The list order above is the canonical order, used for validation, normalisation and pickers.
- **Backend:**
  - `PROPERTY_TYPES` in `app/deals.py` becomes the four slugs above, in that order.
  - Everything that reads `PROPERTY_TYPES` follows automatically:
    - deal create and edit validation (at least one type, known types only)
    - partner-criteria validation (known types only, empty allowed)
    - the catalogue `property_type` filter
  - No other backend logic changes.
- **Migration `0006`** (data only, no schema change), run in one transaction:
  - **Deals:** set every deal's `property_type_tags` to a single-element array with one of the four slugs, chosen at random per deal (Postgres `random()`). The existing `ck_deals_tags_not_empty` rule stays and keeps holding.
  - **Partner criteria:** remove any tag not in the new list from `partner_profiles.property_type_tags`. Today every stored tag is an old type, so this empties them, which means "all property types".
  - **Downgrade:** a no-op with a comment explaining why. The old tags are cleared on purpose and can't be restored.
- **Frontend:**
  - **Types and labels:** in `composables/useDeals.ts`, `PROPERTY_TYPES` becomes the four slugs. Add a `PROPERTY_TYPE_LABELS` map (slug to label) and a `propertyTypeLabel(slug)` helper that falls back to the raw value for an unknown slug.
  - **Use labels everywhere a type is shown or picked:**
    - `components/DealForm.vue` and `components/CriteriaEditor.vue`: checkbox items become `{ label, value }`.
    - `pages/deals/index.vue`: the filter select items, and the badges on catalogue cards.
    - `pages/deals/[id]/index.vue`: the badges on the deal detail photo.
    - `pages/profile.vue`: the specialisms badges.
    - `describeTypes` in `composables/usePartners.ts` joins labels. It's used on `/partners` and on the profile fallback.
  - **Landing page copy** (found during build by the old-name grep): `pages/s/[slug].vue` says "analysed UK commercial and mixed-use property deals". Change it to "analysed UK development and residential property deals", matching the project plan's updated section 1.
- **Tests:** replace old type values in `backend/tests` (factories, schema, filter, criteria and visibility tests, and API tests) with the new slugs. Add schema tests showing:
  - each new slug is accepted, and an old slug such as `retail` is rejected as unknown, for both deals and partner criteria
  - tags are normalised to the canonical order

## Out of scope

- Mapping old types to new ones (decided: clear, don't map).
- Allowing untagged deals: the at-least-one rule stays.
- Investor requirements and their use of types (feature 19).
- Re-tagging deals by hand: the operator can edit a deal's random type later through the existing edit form.
- Redirecting or rewriting old filter URLs: `?property_type=retail` now gets the existing "Some filter values are invalid" message.
- Open findings F-02, F-04, F-05, F-06, F-09, F-12, F-13 and F-17.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step commit prompts. `/complete` creates the final feature commit.

## Build steps

- [x] **Step 1 - Backend types, migration and tests** - Change `PROPERTY_TYPES`, add migration `0006`, and update and extend the tests as described under In scope.

  *Done when:*
  - **Tests:** `docker compose exec backend pytest` passes, including the new accept/reject/order tests for deals and criteria. The `deal_test` database migrates to `0006`.
  - **Migration on the dev database:** after `docker compose exec backend alembic upgrade head`:
    - every deal has exactly one tag, and it is one of the four slugs
    - no partner criteria contain a tag outside the four
    - the deal count is unchanged
  - **API checks:**
    - `GET /deals?property_type=retail` returns 422.
    - `GET /deals?property_type=<one of the new slugs>` returns 200 with only deals carrying that tag.
- [x] **Step 2 - Frontend labels and pickers** - Update `useDeals.ts` and `usePartners.ts`, and use labels on every page and component listed under In scope.

  *Done when:*
  - `npm run build` passes, and a grep of `frontend/app` for the old type names finds nothing.
  - In Chrome as the operator:
    - **New deal / edit deal:** the four labelled checkboxes. Saving with none checked still shows "Choose at least one property type.". Editing a deal to a new type saves and shows its label. Restore that deal's type afterwards.
    - **Catalogue:** the filter lists Any plus the four labels. Choosing one filters the cards and puts the slug in the URL. Cards show labels.
    - **Deal detail:** the photo badges show labels.
    - **`/partners`:** a partner's criteria editor offers the four labelled checkboxes. The summary shows "All property types" for empty criteria, and labels once types are set. Restore any criteria changed for the check.
  - As a partner on `/profile`, specialisms show labels (or "All property types").
  - The console is clean.
  - The colour grep (`grep -rnE "bg-white|text-black|(bg|text|border|ring)-(red|green|amber|yellow|blue|emerald|zinc|slate|gray|teal)-[0-9]" frontend/app`) returns nothing.
  - `npm run build` and `docker compose exec backend pytest` pass.

## Files / areas

- `backend/app/deals.py`: `PROPERTY_TYPES`
- `backend/alembic/versions/0006_property_types.py`: new data migration
- `backend/tests/`: `factories.py`, `test_deal_schemas.py`, `test_deal_filters.py`, `test_partner_criteria.py`, `test_visibility.py`, `api/test_visibility_api.py`
- `frontend/app/composables/useDeals.ts` and `usePartners.ts`
- `frontend/app/components/DealForm.vue` and `CriteriaEditor.vue`
- `frontend/app/pages/deals/index.vue`, `deals/[id]/index.vue`, `profile.vue` (and `partners.vue` through `describeTypes`)

## Data / contracts

- **Persisted values:**
  - `deals.property_type_tags` and `partner_profiles.property_type_tags` stay `varchar(32)[]`. Their values must be from the four slugs (all are 21 characters or fewer).
  - Deals still need at least one tag (database check plus API validation). Partner criteria may be empty, which means all types.
- **API:**
  - Request and response field names and shapes are unchanged; only the allowed values change.
  - An unknown type returns 422 with the existing messages ("unknown property types: ..." for bodies; filter validation for the `property_type` query).
- **Migration:**
  - Each existing deal's single new type is random and not reproducible. This was chosen by the user, and the operator can correct it on the edit form.
  - The migration runs in every environment where it is applied. There is no production yet.
- **Visibility:** feature 4's rules are unchanged. With partner criteria emptied, partners and their investors see all types until the operator sets new criteria.
- **User text:** labels come from a fixed map. Tags render through interpolation or component props, never `v-html`.

## Testing

- **Backend (pytest, the test gate for logic):**
  - updated tests for the new slugs
  - new accept/reject/order tests for deal tags and criteria tags
  - the migration runs on `deal_test` through the existing test setup
- **Migration on real data:** checked with SQL on the dev database (see Step 1). Its randomness is not unit-tested.
- **Frontend (no test runner):**
  - `npm run build`
  - the old-type grep
  - the Chrome checks in Step 2

Report exactly what ran.

## Notes for the AI

- **Single source:**
  - The backend validates against `PROPERTY_TYPES` only.
  - The frontend keeps its own copy in `useDeals.ts` (as today), plus the label map.
  - Keep the two lists in the same order.
- **Migration SQL:** pick a random element per row with a volatile expression, for example `(ARRAY['consented-sites','permitted-development','short-leases','residential-blocks'])[1 + floor(random() * 4)::int]`, so each row gets its own value. For criteria, keep only tags in the new list, for example with `array(select t from unnest(property_type_tags) t where t = any(<new list>))`.
- **Dev data:**
  - The dev database's 6 deals are re-tagged by the migration. That's expected.
  - Don't otherwise edit real deals or criteria except where a check says to, and restore them afterwards.
- **Old URLs:** don't add compatibility handling for old slugs.
- **Proportionality:**
  - Use one label map and one helper; add no new component, composable file, dependency or config.
  - Use one data migration; make no schema change.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9558,"specSha256":"0d079a44da2c418f9aff5e4fa85ae723095a4085f0b2ed1e1619d9a71e10f763","branch":"refs/heads/feature/property-types-update","head":"eb949413f262db47532a6be14e0005d1dcfcdced","baseRef":"refs/heads/main","baseCommit":"e542a7c2f1a7d2e02158e926f80ea01646a68ed0","sourceTree":"82dfa57f475823c668e768ac412552e5f47ce15d","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** eb949413f262db47532a6be14e0005d1dcfcdced
**Base commit:** e542a7c2f1a7d2e02158e926f80ea01646a68ed0
**Base ref:** main
**Spec hash:** 0d079a44da2c418f9aff5e4fa85ae723095a4085f0b2ed1e1619d9a71e10f763
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-05T17:34:49Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-05T17:35:52Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `e542a7c2f1a7d2e02158e926f80ea01646a68ed0..eb949413f262db47532a6be14e0005d1dcfcdced` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD = target, merge base = base, spec hash matches, only review.md differs)
- `docker compose exec -T backend pytest -q`: pass (175 passed)
- `(cd frontend && npm run build)`: pass
- Read-only `psql` queries on the dev `deal` database: pass (alembic at 0006; 6 deals, each with exactly one tag from the four slugs; 3 partner criteria all `{}`; 0 rows violating the one-new-tag rule)
- `curl GET /deals?property_type=retail` and `?property_type=short-leases` (unauthenticated): 401 for both, so the 422/200 contract was not exercised over HTTP
- Old-type grep over `backend` and `frontend/app`, and the spec's colour grep over `frontend/app`: pass (old names only in the new rejection tests; colour grep empty)

### Evidence

- Delta reviewed: 21 files; code scope `backend/app/deals.py`, `backend/alembic/versions/0006_property_types.py`, 6 backend test files, `frontend/app` composables (`useDeals.ts`, `usePartners.ts`), `DealForm.vue`, `CriteriaEditor.vue`, `pages/deals/index.vue`, `pages/deals/[id]/index.vue`, `pages/profile.vue`, `pages/s/[slug].vue`; doc changes in `AGENTS.md` and `blueprint/` read for consistency.
- Migration 0006: `1 + floor(random() * 4)::int` yields indices 1-4 per row (volatile `random()`); criteria filter via `ARRAY(SELECT ... unnest ... WHERE t = ANY(new))` on a NOT NULL column; downgrade is a commented no-op; no schema change. Slugs fit `varchar(32)`.
- Backend validation (`schemas._normalise_tags`, `DealFilters.property_type: Literal[PROPERTY_TYPES]`, criteria tags) all read `PROPERTY_TYPES`; no other backend logic changed. Visibility (`visibility.py:37`) unchanged.
- Frontend: every tag display/picker in `frontend/app` now uses `propertyTypeLabel` or `PROPERTY_TYPE_ITEMS`; labels render through props/interpolation, no `v-html`. Frontend and backend lists share the canonical order.
- New tests cover accept of each slug, rejection of all seven old slugs with the "unknown property types" message, and canonical ordering, for both deals and criteria.

### Findings

- None

### Remaining risk

- Spec Step 2 Chrome checks (labelled pickers, catalogue filter, detail badges, `/partners`, `/profile`, console) were not re-run by the reviewer; only the build and code reading cover the UI.
- Authenticated API checks (`property_type=retail` -> 422, new slug -> 200 filtered) were not exercised over HTTP because login would write rows; covered only by schema-level tests (`DealFilters(property_type="castle")`) and code reading.
- The migration's behaviour on populated data is evidenced only by the current dev database state; the test database migrates from empty and the randomness is not unit-tested (per spec).
- No lint, format, or typecheck command is configured; no frontend unit test runner exists.

## Try it now

Run or do:

With the stack running (`docker compose up --build`), sign in as `op@example.com`, open http://localhost:3000/deals, open the **Property type** filter, choose **Permitted Development** and apply. Then open http://localhost:3000/deals?property_type=retail.

Expected:

The filter lists Any, Consented Sites, Permitted Development, Short Leases and Residential Blocks. After applying, the URL ends `?property_type=permitted-development` and only cards with a **Permitted Development** badge remain. The old `retail` link shows "Some filter values are invalid. Check them and try again."

This proves:

The four new property types replace the old seven end to end: labels on screen, slugs in URLs, and old types rejected.
