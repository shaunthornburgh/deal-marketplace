# Feature: Partner investor list

**From build-plan:** feature 19
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/partner-investor-list`

## Goal

Partners can see the investors linked to them and set each investor's requirements: property types and locations (outcodes or postcode areas, each outcode with an optional radius). Requirements narrow what that investor sees, within the partner's criteria; this extends feature 4's visibility rules. Investors can view their own requirements on a read-only "My requirements" page, but can't edit them.

Decisions already made:
- Empty requirements narrow nothing, so the investor sees all of their partner's matches.
- Investors reach their requirements from the account menu.
- Revision 1 (Step 4): the raw lat/lng radius centre and deal coordinates are removed.
- Revision 2 (Step 5): each location entry can carry its own radius. `M1 + 10 km` matches deals whose outcode is within 10 km of M1. Area entries such as `M` still match the whole area and never take a radius. Full postcodes are not accepted. Positions come from a bundled outcode file, not from user input or a network call.
- The outcode file is `postcodes.csv` from github.com/Gibbs/uk-postcodes, licensed CC0-1.0. It was downloaded once, with your approval, and reduced to outcode, latitude and longitude: 2,856 outcodes. The repo has been archived since 2018 and doesn't name its source. An outcode missing from the file still matches exactly, but a radius can't be set on it.

## In scope

### Data (new table `investor_requirements`, migration `0007`)

- **Columns:**
  - `investor_id` uuid, primary key, FK `users.id` `ON DELETE CASCADE`
  - `property_type_tags` `varchar(32)[]` not null, default `'{}'`
  - `locations` `jsonb` not null, default `'[]'` (see "Per-outcode radius" below)
  - `updated_at` timestamptz, not null, default `now()`
- **When rows exist:** a row is created on the first save. No row means empty requirements.
- **No partner column:** the owning partner always comes from `investor_attributions.partner_id` at request time, so the row stays correct if the attribution ever changes.
- **SQLAlchemy model:** `InvestorRequirements` in `app/models.py`.

### Per-outcode radius (revision 2, Step 5)

- **Location entry:** `{"code": str, "radius_km": number | null}`.
  - `code` is an outcode (`M1`) or a postcode area (`M`), normalised and validated as `OutcodeEntries` is today. Duplicate codes are rejected, and there are at most 50 entries.
  - `radius_km` is optional, with 0 < r ≤ 1000, the bound feature 4 already used. A radius is only allowed on an outcode that appears in the outcode file. An area entry, or an outcode the file doesn't know, returns 422 if it has a radius.
- **Storage:**
  - `partner_profiles.outcodes` and `investor_requirements.outcodes` become `locations jsonb not null default '[]'`.
  - The migration (still the unmerged `0007`) converts existing partner outcodes into entries with a null radius.
  - The downgrade turns the codes back into `outcodes` and drops the radii.
- **API:**
  - `PartnerCriteria`, `PartnerCriteriaPatch`, `InvestorRequirements` and `InvestorRequirementsPatch` replace `outcodes` with `locations: list[LocationEntry]`.
  - `outcodes` is no longer accepted and returns 422 through `extra="forbid"`.
- **Matching:** a deal matches an entry when one of these holds:
  - the entry is an area that matches, as today
  - the entry is an outcode equal to the deal's outcode
  - the entry has a radius, both outcodes are in the file, and the great-circle distance between them is no more than the radius
  - Empty locations, or UK-wide for partners, still match everything. `NO_DEALS` still matches nothing.
- **Positions:** `backend/app/data/outcodes.csv` (columns `outcode,latitude,longitude`), with a short source and licence note next to it.
  - It is loaded once into a dict in `app/geo.py`, along with a `distance_km` helper.
  - Deals keep no coordinates; their position comes from their outcode.
- **Frontend:**
  - The editor replaces the single outcodes text field with rows. Each row has an outcode or area input, an optional "Radius (km)" input, a "Remove" button, and there is an "Add location" button.
  - A 422 on `locations` shows one message under the rows: "Check location N: use an outcode such as M1 or an area such as M; a radius (1–1000 km) needs a known outcode."
  - Summaries read like `M1 + 10 km, SK1, M`.
- **Plans:** location wording becomes "outcodes or postcode areas, each outcode with an optional radius".

### Removing the radius and deal coordinates (revision 1, Step 4)

- **Migration:** the unmerged `0007` both creates `investor_requirements` without radius columns and removes radius and coordinates elsewhere:
  - drops `ck_partner_profiles_radius_all_or_none` and `partner_profiles.centre_lat`, `centre_lng` and `radius_km`
  - drops `ck_deals_lat_lng_pair` and `deals.lat` and `lng`
  - The downgrade re-adds the dropped columns and constraints, nullable and empty. Dropped values can't be restored.
  - The dev and test databases currently sit on the earlier `0007`. Downgrade both to `0006` with the earlier file before replacing it, then upgrade.
- **Backend:**
  - Remove `centre_lat`, `centre_lng` and `radius_km` from `PartnerCriteria`, `PartnerCriteriaPatch`, `InvestorRequirements` and `InvestorRequirementsPatch`. Sending them returns 422 through `extra="forbid"`.
  - Remove `lat` and `lng` from `DealIn`, `DealPatch` and `DealOut`, along with `Lat`, `Lng`, `RadiusKm`, `RADIUS_FIELDS` and `has_radius`.
  - In `visibility.py`, remove `distance_km` and the radius branch of `deal_matches`. Outcode and area matching and UK-wide are unchanged.
  - Update the matching tests and factories.
- **Frontend:**
  - Remove the radius fieldset and its error mapping from `CriteriaEditor`.
  - Remove the coordinates part of `describeLocation`.
  - Remove the latitude and longitude fields from `DealForm`, and their error messages from `useDeals`.
  - Remove the coordinates from the deal detail page and from the `Deal` types.
- **Plans:** update the location wording in `project-plan.md` and `build-plan.md` (outcodes, no radius), and the matching lines of the overview with its source hash.

### Schemas (`app/schemas.py`)

- **`InvestorRequirements`** (out): `property_type_tags`, `locations` (after Step 5). Empty defaults.
- **`InvestorRequirementsPatch`:**
  - Uses the same field validators as `PartnerCriteriaPatch`: `CriteriaTags` (known types, canonical order, empty allowed), `OutcodeEntries`.
  - Has the same "lists can't be null" rule, via one shared helper used by both patch models.
  - Has no `uk_wide`, and `extra="forbid"` rejects it.
- **`LinkedInvestorOut`:**
  - `user_id`, `name`, `email`
  - `linked_at`, the attribution's `created_at`
  - `requirements: InvestorRequirements`
- **`MyRequirementsOut`:** `partner_display_name`, `requirements`.

### API (`app/routers/partners.py`)

- **`GET /me/investors`** (partner only, through `require_roles`):
  - Returns the investors whose `investor_attributions.partner_id` is the caller, as `list[LinkedInvestorOut]`.
  - Sorted by lower-case name, then id.
  - Requirements are empty when there's no row.
- **`PATCH /me/investors/{investor_id}/requirements`** (partner only):
  - Body: `InvestorRequirementsPatch`.
  - Returns 404 `{"detail": "investor_not_found"}` unless that investor is attributed to the caller. The same 404 applies to unknown ids, so it never reveals another partner's investors.
  - Saves atomically: insert the row with `ON CONFLICT DO NOTHING`, then load it, apply only the sent fields, set `updated_at = now()` and commit.
  - Returns the updated `LinkedInvestorOut`.
- **`GET /me/requirements`** (investor only):
  - Returns `MyRequirementsOut` for the caller's partner, using the partner's profile `display_name`.
  - Returns 404 `{"detail": "no_partner"}` when the investor has no attribution (operator-invited).
- **Other access:**
  - The operator gets no access to these endpoints; they get 403 like any wrong role.
  - Signed-out callers get the existing 401.

### Visibility (`app/visibility.py`, `app/routers/deals.py`)

- **`viewer_criteria` returns `list[PartnerCriteria] | None`:**
  - Operator: `None`, meaning unrestricted.
  - Partner: their own criteria.
  - Investor with no partner: `None`.
  - Partner-linked investor:
    - their partner's criteria, or `NO_DEALS` when the partner has no profile, as today
    - plus their requirements, converted to `PartnerCriteria` with `uk_wide=False`, when a row exists
- **New `deal_visible(criteria_list, deal)`:** `True` when every entry matches through the existing `deal_matches`.
- **Empty requirements narrow nothing:** `deal_matches` already returns `True` for empty criteria.
- **Callers:** `list_deals` and `get_visible_deal_or_404` use `deal_visible`, so the deal list, deal detail and reserving (`reservations.py` calls `get_visible_deal_or_404`) all apply requirements. A deal outside the requirements reads as not found, as today.

### Frontend

- **`components/CriteriaEditor.vue`:** generalise it so `/partners` and `/investors` share it.
  - **Props:** `criteria`, `save: (body) => Promise<criteria>`, `allowUkWide` (default `true`), `typesLegend`, `clearedMessage`.
  - The component no longer calls `updateCriteria` itself.
  - `/partners` passes a `save` that calls `updateCriteria` and updates its row. Its behaviour and copy stay exactly the same.
  - With `allowUkWide=false`, the UK-wide checkbox isn't rendered and `uk_wide` isn't sent.
- **`composables/usePartners.ts`:**
  - Types: `InvestorRequirements`, `LinkedInvestor`, `MyRequirements`.
  - Calls: `myInvestors()`, `updateInvestorRequirements(investorId, body)`, `myRequirements()`.
  - An optional "empty" text for `describeTypes` and `describeLocation`, so requirements read "Any property type" and "Any location" instead of the partner wording.
- **`pages/investors.vue`** (partner only):
  - **Heading:** `h1` "Investors" with a muted subtitle: "Investors linked to you. Their requirements narrow the deals they see, within your specialisms."
  - **States:**
    - Loading: "Loading investors..."
    - Error: the `UNEXPECTED_ERROR` alert
    - Empty: "No investors are linked to you yet." with a link to `/invites`
  - **List:** a `ul` of cards, one per investor:
    - name (`h2`), email, and "Linked {date}" in `en-GB` format
    - a `dl` with Property types (labels) and Location
    - a `details` "Edit requirements" holding `CriteriaEditor` with `allowUkWide=false`, `typesLegend="Property types (none = any)"` and `clearedMessage="Requirements cleared. This investor sees all your matching deals."`
- **`pages/requirements.vue`** (investor only):
  - **Heading:** `h1` "My requirements".
  - **States:**
    - Loading: "Loading..."
    - Error: the `UNEXPECTED_ERROR` alert
    - No partner (404 `no_partner`): "You were invited by the Deal Marketplace team, so you see all available deals."
  - **Ready:**
    - "Set by {partner}. You see deals that match these and {partner}'s specialisms."
    - a `dl` with Property types (label badges, or "Any property type") and Location (or "Any location")
  - No edit controls.
- **Shell and access:**
  - **Middleware (`middleware/auth.global.ts`):** `/investors` is partner-only and `/requirements` is investor-only. Other roles are sent to `/`, the same as `/profile`.
  - **Sidebar:** in `layouts/default.vue`, a new `NAV` item "Investors" (`/investors`, `i-lucide-users`) for partners.
  - **Account menu:** investors get "My requirements" (`/requirements`, `i-lucide-list-filter`) between the name label and Sign out.
  - **Navbar title:** "My requirements" on `/requirements`, alongside the existing `/profile` fallback.

## Out of scope

- **Operator editing or viewing investor requirements:** not requested.
- **Investors editing their own requirements:** they can view them only.
- **Changing attribution:** linking and unlinking investors are features 3 and 9.
- **Referred-buyer stats or fee data:** feature 12.
- **Recommending deals to investors:** feature 10.
- **UK-wide on requirements:** empty locations already mean no narrowing.
- **Open findings:** F-02, F-04, F-05, F-06, F-09, F-12, F-13 and F-17.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step commit prompts. `/complete` creates the final feature commit.

This feature changes authorization and adds a migration, so the `when-sensitive` independent review applies. `/implement` will ask to approve a review checkpoint before the fresh reviewer runs.

## Build steps

- [x] **Step 1 - Requirements data and API** - Add the model, migration `0007`, schemas (with the shared patch helper) and the three endpoints described under In scope, plus tests.

  *Done when:*
  - **pytest:** `docker compose exec backend pytest` passes, with new tests for:
    - **Schemas:** a requirements patch accepts new types and outcodes. It rejects `uk_wide`, old types and null lists. `PartnerCriteriaPatch` tests still pass.
    - **API, listing:** a partner lists only their own investors, sorted, with empty requirements before any save.
    - **API, saving:** PATCH creates the row and then updates only the sent fields. PATCH on another partner's investor, or an unknown id, returns 404 `investor_not_found`.
    - **API, role checks:** investor and operator get 403 on `/me/investors` and on the PATCH. Partner and operator get 403 on `/me/requirements`. Signed-out callers get 401.
    - **API, `/me/requirements`:** a linked investor gets their partner's display name and requirements, and an operator-invited investor gets 404 `no_partner`.
  - **Migration:** `alembic upgrade head` puts the dev database on `0007` and creates the table.
- [x] **Step 2 - Visibility narrowing** - Switch `viewer_criteria` to a list, add `deal_visible`, and use it in `list_deals` and `get_visible_deal_or_404`.

  *Done when:*
  - **pytest:** `docker compose exec backend pytest` passes, with new tests for:
    - **Unit:** a deal must match both partner criteria and requirements. Empty requirements change nothing. Partners and the operator are unaffected.
    - **API:**
      - a linked investor's list drops deals outside their requirements, and fetching such a deal by id returns 404
      - reserving such a deal is refused the same way it is for a deal outside partner criteria
      - clearing the requirements restores the full partner-matched list
      - an operator-invited investor still sees all deals
    - **Existing tests:** the feature 4 visibility tests still pass unchanged in meaning.
- [x] **Step 3 - Frontend: investor list, editor and My requirements** - Generalise `CriteriaEditor`, add `pages/investors.vue` and `pages/requirements.vue`, and update the middleware, sidebar, account menu and navbar title.

  *Done when:*
  - `npm run build` passes.
  - **In Chrome as a partner (`partner@example.com`):**
    - "Investors" appears in the sidebar, and `/investors` lists their linked investors, or the empty state when there are none.
    - Editing an investor's requirements (one type plus an outcode) saves, shows "Requirements saved." (or the editor's existing saved message) and updates the summary. The editor has no UK-wide checkbox.
    - A bad outcode shows its field error.
    - Clearing shows the cleared message.
    - With the backend stopped, saving shows the unexpected-error alert. Restart the backend afterwards.
  - **In Chrome as that investor:**
    - The account menu has "My requirements", and `/requirements` shows the partner's name and the requirements read-only, with labels.
    - The catalogue shows only deals inside both the partner criteria and the requirements.
    - After the partner clears the requirements, the investor sees all the partner's matches again.
  - **As an operator-invited investor:** `/requirements` shows the "invited by the Deal Marketplace team" message.
  - **As the operator:**
    - `/partners` criteria editing works exactly as before: UK-wide is still shown, and saving and clearing work.
    - `/investors` and `/requirements` redirect to `/`, and so does `/investors` for an investor.
  - **Layout:** one `main` and one `h1` per new page. No horizontal scroll at 390px. A contrast scan of both new pages passes in light and dark mode. The console is clean.
  - **Final gates:** the colour grep (`grep -rnE "bg-white|text-black|(bg|text|border|ring)-(red|green|amber|yellow|blue|emerald|zinc|slate|gray|teal)-[0-9]" frontend/app`) returns nothing, and `npm run build` and `docker compose exec backend pytest` pass.
  - **Test data:** if no partner-linked investor exists, create one through the existing invite flow (partner invite, then accept via the Mailpit link) and note it. Restore any requirements changed during the checks.

- [x] **Step 4 - Outcode-only locations (revision)** - Remove the radius from partner criteria and investor requirements, and coordinates from deals, as described under "Removing the radius and deal coordinates".

  *Done when:*
  - **Migration:** after the downgrade and re-upgrade, the dev database is on `0007`. `\d` shows no radius columns on `partner_profiles` or `investor_requirements`, and no `lat`/`lng` on `deals`. `alembic check` reports no drift.
  - **pytest:** `docker compose exec backend pytest` passes, with:
    - **Schemas:** `centre_lat`, `centre_lng` and `radius_km` return 422 on both patch models, and `lat`/`lng` return 422 on `DealIn` and `DealPatch`.
    - **Visibility:** area and exact outcode matching, UK-wide and empty criteria behave as before. Radius tests are removed.
  - **Grep:** `grep -rniE "radius|centre_l|latitude|longitude|\blat\b|\blng\b|distance_km" backend/app frontend/app` returns nothing.
  - `npm run build` passes, and the colour grep is empty.
  - **In Chrome:**
    - The `/partners` and `/investors` editors show property types and outcodes only (plus UK-wide on `/partners`). Saving and clearing still work.
    - The deal form has no latitude or longitude fields, and creating or editing a deal still works.
    - The deal detail page shows the outcode only.
    - The console is clean.
  - **Test data:** restore any criteria, requirements or deals changed during the checks.

- [x] **Step 5 - Per-outcode radius (revision 2)** - Add `locations` entries with an optional per-outcode radius, backed by the bundled outcode file, as described under "Per-outcode radius".

  *Done when:*
  - **Migration:** after the downgrade and re-upgrade, the dev and test databases are on `0007` with `locations jsonb` on both tables and no `outcodes` column. `alembic check` reports no drift.
  - **pytest:** `docker compose exec backend pytest` passes, with:
    - **Schemas:**
      - Entries are normalised, and duplicates and more than 50 entries are rejected.
      - A radius on an area entry, on an unknown outcode, of 0 or below, or above 1000 is rejected.
      - `outcodes` is rejected on all four models.
    - **Geo:** M1 to M20 falls within a plausible range, and an unknown outcode has no position.
    - **Visibility:**
      - `M1 + 5 km` matches a deal in a nearby outcode and not a distant one.
      - Exact and area matching are unchanged.
      - A deal outcode missing from the file only matches exactly.
      - Requirements with a radius still can't widen past the partner's criteria.
    - **API:** a partner saves requirements with a radius, and the linked investor's deal list narrows accordingly.
  - `npm run build` passes, and the colour grep is empty.
  - **In Chrome:**
    - On `/partners` and `/investors`, the editor adds, edits and removes location rows. It saves `M1` with 10 km, the summary shows `M1 + 10 km`, a radius on `M` shows the error message, and clearing works.
    - As a linked investor, the deal list reflects a radius requirement.
    - The new rows have labelled inputs, no horizontal scroll at 390px, and pass a contrast scan in light and dark mode. The console is clean.
  - **Test data:** restore any criteria and requirements changed during the checks.

- [x] **Step 6 - Repair F-20 and F-21** - Fix two review findings in location entry handling.
  - **F-20:** location lists over 50 entries are rejected before each entry is validated, and duplicates are found in linear time with `Counter`.
  - **F-21:**
    - The editor reports errors against the row number shown on screen, even when blank rows are skipped.
    - A row with a radius but no outcode is not silently dropped. It shows "Check location N: enter an outcode for this radius." and nothing is sent.

  *Done when:*
  - **pytest:** `docker compose exec backend pytest` passes, with:
    - a test that a 20,000-entry `locations` list is rejected in well under a second
    - the existing duplicate and 50-entry tests still passing
  - `npm run build` passes.
  - **In Chrome:**
    - With row 1 blank and row 2 holding `M` with a radius, the message names location 2.
    - A row with a radius but no code shows the "enter an outcode" message, and no request is sent.
    - A normal save still works.
  - **Findings:** F-20 and F-21 are marked `fixed` in the ledger, for `/audit` to close.

## Files / areas

- **Backend:**
  - `backend/app/models.py`, `schemas.py`, `visibility.py`
  - `routers/partners.py`, `routers/deals.py`
  - `backend/alembic/versions/0007_investor_requirements.py`
  - **Tests:**
    - `backend/tests/test_partner_criteria.py`, or a new `test_investor_requirements.py` for the schemas
    - `test_visibility.py`
    - `tests/api/test_investor_requirements_api.py` (new)
    - `tests/api/test_visibility_api.py`
    - `tests/factories.py` for any helpers
- **Frontend:**
  - `frontend/app/components/CriteriaEditor.vue`
  - `composables/usePartners.ts`
  - `pages/partners.vue`, `pages/investors.vue` (new), `pages/requirements.vue` (new)
  - `middleware/auth.global.ts`, `layouts/default.vue`
  - Step 4: `components/DealForm.vue`, `composables/useDeals.ts`, `pages/deals/[id]/index.vue`
  - Step 4 backend tests: `test_partner_criteria.py` and `test_deal_schemas.py`
  - Step 5: `backend/app/data/outcodes.csv` and its source note, `backend/app/geo.py`, `test_geo.py`
- **Plans:** `blueprint/project-plan.md`, `blueprint/build-plan.md`, `blueprint/context/project-overview.md`

## Data / contracts

- **Trust boundary:**
  - Role checks happen server-side through `require_roles`.
  - The owning partner is checked server-side by querying `investor_attributions` for `(investor_id, partner_id = caller)`. Client-supplied ids are never trusted.
  - Investors only ever read their own row, keyed by the session user.
- **Errors:**
  - 401 signed out and 403 wrong role, both existing.
  - 404 `investor_not_found` and 404 `no_partner`.
  - Validation failures return 422 with the existing FastAPI shape. The frontend maps them to field messages (`property_type_tags`, `locations`).
- **Response shapes:** as in the In scope schemas. `linked_at` and `updated_at` are ISO-8601 UTC. Nothing new is stored on users or attributions.
- **Visibility contract:** a linked investor sees a deal only when it matches their partner's criteria **and** their requirements. Empty requirements match everything. Partners, the operator and operator-invited investors are unchanged.
- **Personal data:** a partner sees the name and email of their own linked investors only. That's the same class of data they already see on access requests.
- **User text:**
  - Names, emails and partner display names render through interpolation only, never `v-html`.
  - Type labels come from `propertyTypeLabel`.

## Testing

- **Backend (pytest, the logic gate):** schema, API, authorization and visibility tests as listed per step. They use the existing `deal_test` database and factories.
- **Frontend (no runner):**
  - `npm run build`
  - the Chrome checks in Step 3 (partner, linked investor, operator-invited investor, operator; save, validation, clear and error states; 390px; light and dark contrast)
- **Independent review:** required by `when-sensitive`, for authorization and a migration.

Report exactly what ran.

## Notes for the AI

- **`deal_matches` stays unchanged.** Requirements reuse it by converting to `PartnerCriteria(uk_wide=False, ...)`. Don't duplicate the outcode logic.
- **Fail closed stays:**
  - A linked investor whose partner has no profile still gets `NO_DEALS`, whatever their requirements.
  - An investor's requirements can never widen visibility beyond the partner's criteria.
- **Upsert:** use `sqlalchemy.dialects.postgresql.insert(...).on_conflict_do_nothing()` and then load the row. Don't do read-then-insert.
- **CriteriaEditor refactor:**
  - Keep `/partners` byte-for-byte the same in behaviour and copy, and keep the always-rendered `aria-live` status element.
  - Step 4 removes the radius error mapping along with the radius fieldset.
- **Live regions:** status messages use always-rendered `aria-live` elements (F-06/F-09 rule). Errors use `role="alert"`.
- **Width:** new pages use `main class="mx-auto max-w-6xl px-4 py-8"`, like the other signed-in pages.
- **Proportionality:** one table and three endpoints. Reuse `CriteriaEditor`, `deal_matches`, `describeTypes` and `describeLocation`. No new dependency or config.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":25369,"specSha256":"398dc1adc2a1ad62d98cea5f6ece9adcda547ac44e84d9bcb9bf0d066779a388","branch":"refs/heads/feature/partner-investor-list","head":"b124512d9c69b0f8b91529580e8a831c5f70bcf2","baseRef":"refs/heads/main","baseCommit":"3a875fb36fa201ec3c3fedfbf864eaaad01a26a9","sourceTree":"54071f87ee94e74600d3f089a471fc99bef90162","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** b124512d9c69b0f8b91529580e8a831c5f70bcf2
**Base commit:** 3a875fb36fa201ec3c3fedfbf864eaaad01a26a9
**Base ref:** main
**Spec hash:** 398dc1adc2a1ad62d98cea5f6ece9adcda547ac44e84d9bcb9bf0d066779a388
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-06T01:21:31Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-06T01:24:20Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, merge base and spec hash match the request; only review.md and findings.md differ)
- `docker compose exec -T backend pytest -q`: pass (210 passed), run before and after the migration round trip
- `docker compose exec -T backend alembic check`: pass (no new upgrade operations; dev DB at 0007)
- `alembic downgrade 0006` then `alembic upgrade head` on `deal_test` only, then `alembic check` on `deal_test`: pass (location codes kept in order through downgrade, radii dropped as documented; no drift)
- `docker compose exec -T frontend npm run build`: pass
- In-container pydantic probes of `LocationIn`/`LocationEntries` edge cases and error `loc` shapes: pass
- Bundled `outcodes.csv` validation (count, duplicates, code regex, UK lat/lng range): pass
- Overview source-hash recomputation per the overview skill: pass (matches `cd12fb5f...`)
- Colour grep from the spec, skipped/focused-test grep, `v-html` grep on new pages: pass (no matches)

### Evidence

- Authorization: `/me/investors` and the PATCH use `require_roles(Role.partner)`; ownership comes from `investor_attributions (investor_id, partner_id = caller)` with one 404 `investor_not_found` for unknown and other partners' investors (backend/app/routers/partners.py:357-386); `/me/requirements` is investor-only and keyed by the session user. API tests cover 401/403/404 paths.
- Upsert is `INSERT ... ON CONFLICT DO NOTHING` then `SELECT ... FOR UPDATE`; only sent fields are applied through `patch_values`.
- Visibility: `viewer_criteria` keeps fail-closed `[NO_DEALS]` for a missing partner profile, appends requirements only for investors with `uk_wide=False`, and `deal_visible` requires every entry, so requirements only narrow (backend/app/visibility.py:46-79). Radius matching uses bundled positions; unknown outcodes match exactly only.
- Validation: >50 locations rejected in a `BeforeValidator` before entry validation; duplicates via `Counter` after normalisation; radius 0 < r <= 1000 (NaN/inf rejected); radius rejected on areas and on outcodes missing from the file; `extra="forbid"` on entries and patch models.
- Migration 0007 matches the models (`alembic check` clean on dev and `deal_test`); downgrade restores `outcodes`, radius and lat/lng columns and constraints, nullable and empty.
- `backend/app/data/outcodes.csv`: 2,856 unique codes, all match the entry regex, all positions inside UK bounds; loaded once via `functools.cache`; licence note in `backend/app/data/README.md`.
- CriteriaEditor rows have per-row labels, radius-only rows are blocked before sending, and 422 indexes map back to on-screen rows through `sentRows`.
- Plan and overview wording updated consistently; overview source hash verified.

### Findings

- F-20 [P3] closed (repair verified)
- F-21 [P3] closed (repair verified by reading and build; builder Chrome evidence)
- F-18 [P3] open (re-examined, unchanged and unreachable today)
- F-19 [P3] open (re-examined, test gap unchanged)
- No new findings

### Remaining risk

- Check was not required and was not run; no browser or Chrome pass was performed by this reviewer, so the CriteriaEditor rows UI, 390px layout, contrast and console were verified by reading and `npm run build` only.
- No API test exercises the operator `PATCH /partners/{id}/criteria` with `locations`; its JSONB save path shares `patch_values` with the tested requirements PATCH.
- No lint, format, typecheck or frontend unit test commands are configured.
- The bundled outcode file comes from an archived 2018 source with no named upstream; newer outcodes match exactly but cannot take a radius.

## Findings

### 19/F-20 [P3] closed - Location list validation is quadratic and runs before the 50-entry cap

**File:** backend/app/schemas.py:337
**Found:** 2026-12-06 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `_check_locations` finds duplicates with `codes.count(code)` for every code (O(n^2)) and only then checks `len(value) > MAX_LOCATION_ENTRIES` (:340). The request body has no size cap, so one PATCH with a long `locations` list blocks the async event loop during validation. Measured in the backend container: 20,000 entries (about 340 KB of JSON) took 2.25 s to reject; growth is quadratic. Only an authenticated partner (`/me/investors/{id}/requirements`) or the operator (`/partners/{id}/criteria`) can reach it, on an invite-only platform, so P3.
**Suggested fix:** Check the length first, then find duplicates with `collections.Counter` (or a seen-set). Same messages and behaviour; no current requirement is lost.
**Resolution:** Fixed in Step 6 (2026-12-06): `LocationEntries` now has a `BeforeValidator` that rejects lists over 50 entries before any entry is validated, and `_check_locations` finds duplicates with `collections.Counter` (backend/app/schemas.py). New test `test_oversized_location_list_rejected_quickly` rejects 20,000 entries in under 0.5 s. Awaiting `/audit` to close. Closed 2026-12-06 by independent review of 3a875fb..b124512: verified. `LocationEntries` (backend/app/schemas.py:352-354) runs `_reject_long_location_lists` (:336-340) as a `BeforeValidator`, so a list over 50 is rejected before any `LocationIn` is built; `_check_locations` (:343-348) uses `Counter`, linear. Probed in the backend container: 51 entries reject with "at most 50 locations" at loc `locations`; duplicates after normalisation (`M1`, ` m1 `) still reject. `test_oversized_location_list_rejected_quickly` and the existing duplicate and 50-entry tests pass (210 passed). No new defect introduced.

### 19/F-21 [P3] closed - CriteriaEditor drops blank-code rows before mapping errors, so error numbers can point at the wrong row and a radius-only row is discarded silently

**File:** frontend/app/components/CriteriaEditor.vue:59
**Found:** 2026-12-06 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `payload()` filters out rows whose code is blank (:59), but `fieldErrors` maps the 422 `loc` index of the filtered list straight to "Check location N" (:73), while the rows are labelled by their position in the full list (:134). With a blank row 1 and an invalid row 2 (for example `M` with a radius), the message says "Check location 1", which is the blank row. A row with a radius but no code is also dropped without any message, so the user's radius is lost. The spec asks for the message to name location N, and the rows UI is new in this delta.
**Suggested fix:** Keep each payload entry's original row index (for example, build the payload from `form.locations` with their indexes and map the 422 index back), and either flag a radius-only row as an error or keep ignoring only fully blank rows. No current requirement is lost.
**Resolution:** Fixed in Step 6 (2026-12-06): `payload()` records the on-screen row of each sent location (`sentRows`), and `fieldErrors` maps the 422 index back through it. A row with a radius but no outcode is caught before sending and shows "Check location N: enter an outcode for this radius." (frontend/app/components/CriteriaEditor.vue). Chrome: blank row 1 with an invalid row 2 names location 2, a radius-only row sends no request, and a normal save still works. Awaiting `/audit` to close. Closed 2026-12-06 by independent review of 3a875fb..b124512: verified by reading. `payload()` (frontend/app/components/CriteriaEditor.vue:57-68) records `sentRows`, the full-list index of each sent row, and `fieldErrors` (:89) maps the 422 index through `sentRows[index]`, so messages name the on-screen row; FastAPI locs for both field errors (`locations.N.radius_km`) and the entry model validator (`locations.N`) carry that index (probed). `saveForm` (:70-79) finds a radius-only row in the full list and shows "Check location N: enter an outcode for this radius." without sending. `clear()` resets `sentRows`. `npm run build` passes. Chrome not re-run by this reviewer; the builder's Chrome evidence is recorded above. No new defect introduced.

## Try it now

Run or do:

Sign in as `partner@example.com`, open http://localhost:3000/investors, expand "Edit requirements" on Rita Request, and enter `M2` with a radius of `5` in Location 1. Click "Add location", enter `LS10` in Location 2, and click Save requirements. Then sign in as `r1795833166@example.com` and open http://localhost:3000/deals.

Expected:

The partner sees "Requirements saved." and Rita's summary reads "M2 + 5 km, LS10". Rita sees four deals: the three M1 deals (within 5 km of M2) and Leeds warehouse (an exact LS10 match). She doesn't see the B1 or SW1A deals. Leaving Location 1 blank and entering only a radius instead shows "Check location 1: enter an outcode for this radius." and doesn't save.

This proves:

A per-outcode radius narrows a linked investor's deals by distance alongside exact outcode matches, and incomplete rows are reported against the row on screen.
