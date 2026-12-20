# Feature: PD subtypes

**From build-plan:** feature 14
**Build attempt:** 1
**Status:** verified
**Branch:** feature/pd-subtypes

## Goal

Permitted Development stays the parent property type and gains a subtype: `shops-with-uppers`, `office-blocks` or `other-class-e`. The operator sets it on PD deals, agents may send it, and everyone can filter by it. Partner criteria and investor requirements can narrow Permitted Development to chosen subtypes.

## In scope

- **Subtypes:** one canonical list, in this order: `shops-with-uppers` ("Shops with uppers"), `office-blocks` ("Office blocks"), `other-class-e` ("Other Class E").
- **Deals** (decided 2026-12-20):
  - A deal has at most one subtype, and only when tagged `permitted-development`.
  - The operator must choose one when creating or saving a PD deal.
  - Existing PD deals are migrated with no subtype; editing one then requires choosing.
  - Removing the PD tag clears the subtype.
- **Agent push:** `POST /agent/deals` accepts an optional `pd_subtype`. Leaving it out still works, so today's bots don't break.
- **Catalogue filter:** a subtype filter on `GET /deals` and the deals page, offered when Permitted Development is the chosen type.
- **Partner criteria** (set by the operator) and **investor requirements** (set by the partner) gain a PD subtype list:
  - The list can only be set when Permitted Development is among the chosen types.
  - An empty list means every subtype.
- **Visibility matching** (decided 2026-12-20):
  - Criteria covering PD with no subtypes chosen match every PD deal.
  - A PD deal with no subtype matches anyone covering PD, so nothing disappears.
  - A PD deal with a subtype that isn't in the chosen list does not match on PD. It can still match through another of its type tags.
- **Display:** the subtype label on deal cards and the deal page, on the partner profile, and on My requirements.

## Out of scope

- Subtypes for the other three property types.
- Guessing subtypes for existing deals.
- Changing the agent push's other fields or the 409 and 422 contracts from feature 13.
- Editing `project-plan.md`, which is owned by the user.

## Build loop

`workflow.stepReview` is `feature`: build every step, then present one final review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step checkpoint commits. `/complete` makes the feature commit. Independent review is `when-sensitive`, and this feature changes persisted data and visibility rules, so plan for a review checkpoint after Verify.

## Build steps

- [x] **Step 1 - Data model and migration.**
  - Add `PD_SUBTYPES` to `backend/app/deals.py`, next to `PROPERTY_TYPES`, in the order above.
  - `backend/app/models.py` and migration `0012_pd_subtypes.py`:
    - `deals.pd_subtype`: `String(32)`, nullable. Add the check `ck_deals_pd_subtype`: `pd_subtype IS NULL OR (pd_subtype IN (...) AND 'permitted-development' = ANY(property_type_tags))`.
    - `partner_profiles.pd_subtypes` and `investor_requirements.pd_subtypes`: `ARRAY(String(32))`, server default `'{}'`, not null.
    - Existing rows are untouched: deals get `NULL` and criteria get `{}`.
    - The downgrade drops the columns and the check.
  - **Done when:**
    - `alembic upgrade head` and a downgrade/upgrade round trip work on `deal_test`.
    - `alembic check` is clean.
    - The full pytest suite still passes.

- [x] **Step 2 - Deal API: set, validate, filter.**
  - `schemas.py`:
    - `DealIn` and `DealPatch` take `pd_subtype` (a slug from the list, or null).
    - A model check runs on the resulting deal, with the patch merged onto the stored deal in `update_deal`:
      - a subtype without the PD tag is a 422 on `pd_subtype`;
      - a PD-tagged deal without a subtype is a 422 on `pd_subtype`.
    - If a patch removes the PD tag and doesn't send `pd_subtype`, the subtype is cleared.
    - `DealOut` returns `pd_subtype`.
  - `AgentDealIn`:
    - optional `pd_subtype`, normalised like `property_types` (so "Office blocks" becomes `office-blocks`);
    - a 422 if it is sent without the PD tag;
    - allowed to be missing on PD deals.
  - `DealFilters` and `deal_filter_conditions` take `pd_subtype`, which matches only PD deals with that subtype.
  - **Done when:** API and unit tests cover:
    - creating a PD deal with a subtype;
    - a PD deal without one, and a subtype without PD (both 422);
    - editing an existing subtype-less PD deal: saving without a subtype is a 422, and choosing one succeeds;
    - removing PD clears the subtype;
    - agent pushes with and without a subtype, a display-name subtype, and a subtype without PD (422);
    - the filter.

- [x] **Step 3 - Criteria, requirements and visibility.**
  - `PartnerCriteria`, `PartnerCriteriaPatch`, `InvestorRequirements` and `InvestorRequirementsPatch` take `pd_subtypes`, normalised to canonical order with unknown values rejected. Validation runs on the merged result in `update_partner_criteria` and `update_investor_requirements`:
    - a non-empty `pd_subtypes` without PD in `property_type_tags` is a 422;
    - removing PD clears `pd_subtypes`.
  - Change `visibility.deal_matches`:
    - `matched = criteria types ∩ deal types`.
    - If PD is in `matched`, the criteria list subtypes, and the deal's subtype is set but not listed, drop PD from `matched`.
    - When the criteria list types, the deal matches only if `matched` is non-empty. Empty criteria types still match everything, as today.
  - Pass `pd_subtypes` through in `investor_criteria`.
  - **Done when:** unit tests in `test_visibility.py` cover:
    - empty subtypes matching every PD deal;
    - a listed subtype matching;
    - an unlisted subtype not matching;
    - a subtype-less PD deal matching;
    - a deal tagged both PD and another type matching through the other tag;
    - an investor narrowed by their requirements' subtypes.
  - API tests also cover setting and clearing subtypes on criteria and requirements, and the 422s.

- [x] **Step 4 - Frontend for deals.**
  - In `composables/useDeals.ts`, add:
    - `PD_SUBTYPES`, `PD_SUBTYPE_LABELS`, `PD_SUBTYPE_ITEMS` and `pdSubtypeLabel`;
    - `pd_subtype` on `Deal` and `DealInput`;
    - a message for the `pd_subtype` field error.
  - `components/DealForm.vue`:
    - a labelled "PD subtype" select, shown only when Permitted Development is ticked;
    - it is required, and its error is tied to the field like the existing ones;
    - unticking PD clears it.
  - `pages/deals/index.vue`: a "PD subtype" filter, shown when the property-type filter is Permitted Development and kept in the query string like the other filters, plus the subtype label on the card's PD badge (for example "Permitted Development · Office blocks").
  - `pages/deals/[id]/index.vue`: the same label on the type badge.
  - **Done when:**
    - `npm run build` passes.
    - In Chrome as the operator:
      - creating a PD deal requires a subtype and shows it on the card and page;
      - an existing subtype-less PD deal can't be saved until one is chosen;
      - the filter narrows the list.
    - No horizontal scroll at 390px, light and dark contrast at least 4.5:1, and no console errors.

- [x] **Step 5 - Frontend for criteria and requirements.**
  - `components/CriteriaEditor.vue`: PD subtype checkboxes, shown only when Permitted Development is ticked, with the hint "None ticked means every subtype". Unticking PD clears them, and they are sent as `pd_subtypes`. Field errors follow the existing types pattern.
  - `usePartners.ts` types: add `pd_subtypes`.
  - `pages/partners.vue` (operator) and `pages/investors.vue` (partner) get this through the editor.
  - `pages/profile.vue` and `pages/requirements.vue`: show chosen subtypes next to the Permitted Development badge, read-only.
  - **Done when:**
    - `npm run build` passes.
    - In Chrome:
      - the operator sets a partner's PD subtypes;
      - the partner sees them on their profile and sets an investor's;
      - the investor sees them on My requirements;
      - the partner's and investor's deal lists narrow as Step 3 says.
    - The same 390px, contrast and console checks pass.
    - Any test accounts and deals created are deleted afterwards.

- [x] **Step 6 - Docs and overview.**
  - AGENTS.md agent push section: mention the optional `pd_subtype`.
  - `project-overview.md`: replace the PD subtype TODOs with the decisions above: one optional-in-storage subtype on Deal, required on operator save, and `pd_subtypes` on PartnerProfile and InvestorRequirements. Keep the source hash matching the plans.
  - **Done when:** the docs read correctly and the overview hash still matches the plans.

## Files / areas

- **Backend:**
  - `backend/app/deals.py`, `backend/app/models.py`, `backend/alembic/versions/0012_pd_subtypes.py`
  - `backend/app/schemas.py`, `backend/app/visibility.py`
  - routers: `backend/app/routers/deals.py`, `backend/app/routers/agent.py`, `backend/app/routers/partners.py`
- **Tests:**
  - `backend/tests/test_visibility.py`, `test_deal_schemas.py`, `test_deal_filters.py`, `test_partner_criteria.py`, `test_investor_requirements.py`
  - `backend/tests/api/test_visibility_api.py`, `test_investor_requirements_api.py`, `test_agent_api.py`
  - plus a deals API test file for create/edit if none fits
- **Frontend:**
  - `frontend/app/composables/useDeals.ts`, `frontend/app/composables/usePartners.ts`
  - `frontend/app/components/DealForm.vue`, `frontend/app/components/CriteriaEditor.vue`
  - pages: `frontend/app/pages/deals/index.vue`, `frontend/app/pages/deals/[id]/index.vue`, `frontend/app/pages/partners.vue`, `frontend/app/pages/investors.vue`, `frontend/app/pages/profile.vue`, `frontend/app/pages/requirements.vue`
- **Docs:** `AGENTS.md`, `blueprint/context/project-overview.md`

## Data / contracts

| Where | Field | Type | Rule |
| --- | --- | --- | --- |
| `deals` | `pd_subtype` | varchar(32), null | One of the three slugs, only with the PD tag (DB check) |
| `partner_profiles` | `pd_subtypes` | varchar(32)[], default `{}` | Slugs in canonical order; non-empty only with PD in `property_type_tags` |
| `investor_requirements` | `pd_subtypes` | varchar(32)[], default `{}` | Same as partner profiles |

- **Deal create and edit** (`POST /deals`, `PATCH /deals/{id}`, operator only):
  - `pd_subtype: "office-blocks" | ... | null`.
  - A PD-tagged result without a subtype, or a subtype without PD, is a 422 with `loc: ["body","pd_subtype"]`.
  - `DealOut` adds `pd_subtype`.
- **Agent push** (`POST /agent/deals`): optional `pd_subtype`, as a slug or display name. It is a 422 (validation) if sent without the PD tag, or if unknown.
- **Filter:** `GET /deals?pd_subtype=office-blocks`. Unknown values are a 422, like `property_type`.
- **Criteria and requirements:** `PATCH /partners/{id}/criteria` and `PATCH /me/investors/{id}/requirements` accept `pd_subtypes: [...]`. The outputs (`PartnerCriteria`, `InvestorRequirements`) add `pd_subtypes`.
- **Matching:** described in Step 3. Visibility stays server-side, as today.

## Testing

- **Backend:**
  - `docker compose exec backend pytest` (full), plus focused runs of the files above.
  - The migration round trip runs on `deal_test` only, plus `alembic check`.
  - Never run test code or fixtures outside pytest: the dev database has no other guard.
- **Frontend:** `npm run build`, then Chrome checks against the dev stack as the operator, `partner@example.com` and a test investor, all signed in through Mailpit magic links.
- **Baseline:** the backend container was not running when this spec was written (2026-12-20), so the suite was not re-run. Start the stack (`docker compose up -d`) before `/implement`.

## Notes for the AI

- Reuse the existing tag normalisation (`_normalise_tags`, `_normalise_criteria_tags`, `_agent_property_types`) rather than new helpers. Keep subtype order canonical, as types are.
- The DB check is the backstop. The schema checks give the field-level 422s that `DealForm` and `CriteriaEditor` show.
- The agent payload must stay backward compatible: no new required fields.
- Subtype labels are fixed strings from the list. Render them as text, never as HTML.
- Subagents (independent review) must be told not to run code against the dev database.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12243,"specSha256":"988f1129a31425c48f15e2342923ceb2aa7a697774ddb65a23b122251aa336f3","branch":"refs/heads/feature/pd-subtypes","head":"17e3aafddf6741d398b013abf4e5d022d6a9c78e","baseRef":"refs/heads/main","baseCommit":"dbd5022d2d0b115b9a76fac2665a0941ad3ed778","sourceTree":"f13d69d341924179ebb9fe74f397bf2554ebea32","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** 17e3aafddf6741d398b013abf4e5d022d6a9c78e
**Base commit:** dbd5022d2d0b115b9a76fac2665a0941ad3ed778
**Base ref:** main
**Spec hash:** 988f1129a31425c48f15e2342923ceb2aa7a697774ddb65a23b122251aa336f3
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-20T23:10:30Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-20T23:13:30Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `dbd5022d2d0b115b9a76fac2665a0941ad3ed778..17e3aafddf6741d398b013abf4e5d022d6a9c78e` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Fresh-context declaration

This review ran in a fresh, isolated Claude Code subagent (claude-opus-5-5) started without the builder transcript. It received only the handoff prompt and read the project-local Audit skill, `audit/reference/independent-review.md`, the spec and the code. This is a declaration, not cryptographic proof.

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, merge base and spec hash match the request; only `review.md` differed)
- `git diff dbd5022..17e3aaf` (backend, tests, frontend, docs): reviewed in full
- `docker compose exec -T backend pytest -q`: pass (381 passed, 2 warnings)
- `alembic current` / `alembic downgrade 0011` / `alembic upgrade head` / `alembic check`, inside the backend container with `DATABASE_URL` rewritten to end in `/deal_test` (guarded): pass (round trip clean, "No new upgrade operations detected")
- `psql -d deal_test`: read-only inspection of `ck_deals_pd_subtype` and the new columns: pass (check, types, `'{}'` defaults and nullability as specified)
- `npm run build` in a throwaway copy under the frontend container's `/tmp` (to leave the dev `.nuxt`/`.output` untouched): pass
- Ad-hoc pytest probe under the container's `/tmp` for a Pydantic warning: unavailable (pytest could not load the project conftest from outside `/app/tests`; probe deleted, nothing ran against any database)

### Evidence

- Migration `0012_pd_subtypes.py` matches the model: nullable `deals.pd_subtype` with `ck_deals_pd_subtype` (`NULL OR (slug IN list AND 'permitted-development' = ANY(tags))`), and `pd_subtypes varchar(32)[] NOT NULL DEFAULT '{}'` on both criteria tables. Existing rows get NULL / `{}`. The downgrade drops the check and all three columns; the round trip and `alembic check` are clean on `deal_test`.
- Deal create: `DealIn.pd_subtype` is checked against the tags with `required=True`; omitted, null, and subtype-without-PD are 422 on `pd_subtype` (unit and API tests). Deal patch: `update_deal` merges the patch onto the stored deal, clears the subtype when PD is gone and `pd_subtype` was not sent, then re-checks with `required=True` and rolls back on 422. A title-only save of a migrated subtype-less PD deal is a 422 until a subtype is chosen.
- Agent: `pd_subtype` is optional (default None, no new required field), slugified like `property_types` before the `Literal` check, and checked with `required=False`, so existing pushes keep working. The 409/422 contracts from feature 13 are unchanged.
- `visibility.matching_types` follows the spec exactly: it drops PD from the intersection only when the criteria list subtypes and the deal has a subtype that is not listed. Subtype-less PD deals stay visible, multi-tag deals still match through another tag, and empty criteria types still match everything. `investor_criteria` passes `pd_subtypes` through, so requirements narrow as a second entry. `deal_matches` is the only matcher, so no SQL-side path was missed.
- `routers/partners.py`: `_merge_pd_subtypes` runs on the merged row in both update paths. It gives a 422 for non-empty subtypes without PD and clears them when PD is absent. Partner ownership is unchanged: requirements still need the attribution row and use the same 404, criteria stay operator-only, and `PartnerProfilePatch` (extra=forbid) does not let partners set their own subtypes.
- `GET /deals?pd_subtype=` is validated by `DealFilters` (422 on unknown) and becomes `Deal.pd_subtype == value`, which implies PD through the DB check.
- Frontend: `DealForm.vue` shows a required, labelled select only while PD is ticked and clears it on untick, and the field error maps through `FIELD_MESSAGES.pd_subtype`. `CriteriaEditor.vue` shows subtype checkboxes with the help text, clears them on untick, sends `[]` when PD is off and maps the `pd_subtypes` errors. `deals/index.vue` keeps `pd_subtype` in the query string, shows the filter only for PD and clears it on apply when the type changes. Labels render through the `:label` props (text, not HTML).
- Performance: no new queries or loops. Matching stays O(criteria) per deal, as before.

### Findings

- F-32 [P3] open - No test sends an unknown agent pd_subtype or an explicit null subtype on a PD deal patch

### Remaining risk

- The Chrome checks from spec Steps 4 and 5 (390px layout, contrast, console, end-to-end narrowing in the browser) were not re-run by this reviewer. The browser flow is not audited here, and the frontend has no unit test runner.
- The ad-hoc Pydantic probe was unavailable (see Commands). pytest warns that `Field(validate_default=True)` inside `Annotated[PdSubtype | None, ...]` "has no effect" in one context, probably FastAPI's schema cloning. The behaviour it guards (an omitted subtype on a PD create is a 422) is proven by passing unit and API tests.
- The frontend build was run in a temp copy, and `nuxt build` does not typecheck. No lint, format or typecheck commands are configured.
- The overview source hash was not independently recomputed; `/blueprint-doctor` owns that check.

## Try it now

Run or do:

1. Sign in at http://localhost:3000/login as `op@example.com` (link from Mailpit, http://localhost:8025) and open New deal. Tick Permitted Development and save without a subtype, then choose Office blocks and save.
2. On Deals, set Property type to Permitted Development, then PD subtype to Office blocks, and apply.
3. On Partners, open Edit criteria for Pat Partner, tick Permitted Development and Office blocks, and save. Create an Other Class E deal.
4. Sign in as `partner@example.com` and open My profile and Deals.
5. Delete the test deals and clear the criteria afterwards.

Expected:

Step 1 first shows "Choose a PD subtype for a Permitted Development deal.", then saves; the card reads "Permitted Development · Office blocks". Step 2 lists only Office blocks deals. In step 4 the profile shows "Permitted Development · Office blocks" and the Other Class E deal is not listed, while PD deals without a subtype still are.

This proves:

PD deals carry a required subtype on operator save, the catalogue filters by it, and partner criteria (and, the same way, investor requirements) narrow Permitted Development by subtype.
