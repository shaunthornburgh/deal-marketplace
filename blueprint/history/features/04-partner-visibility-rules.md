# Feature: Partner visibility rules

**From build-plan:** feature 4
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/partner-visibility-rules`
**Fixes:** F-08

## Goal

Partners specialise by property type and geography. A partner, and every investor attributed to that partner, sees only the deals that match the partner's criteria, enforced on the server. The operator sees everything, and so do investors with no partner attribution (operator direct). This feature also makes `source_reference` operator-only in the API (F-08).

## In scope

- Partner criteria on `partner_profiles`: `property_type_tags`, `outcodes`, `uk_wide`, and `centre_lat`/`centre_lng`/`radius_km`. Added by migration `0004`, with existing partners starting unrestricted.
- A pure matching rule `deal_matches(criteria, deal)` and a viewer scope `viewer_criteria(db, user)`, with full unit tests.
- Server-side enforcement on `GET /deals`, `GET /deals/{id}` and `GET /deals/{id}/photos/{photo_id}`. A deal outside the viewer's scope behaves exactly like a missing one (404).
- F-08: `source_reference` is returned only to the operator, and is `null` for partners and investors.
- Operator-only editing of each partner's criteria: the API, plus an editor on `/partners`.
- A read-only "Your specialisms" summary on the partner's `/profile`.

## Out of scope

- Partners editing their own criteria. The operator owns them, by decision.
- Postcode geocoding or a map picker. The centre is entered as lat/lng.
- Recommend/send (feature 8) and reservations (feature 5). Those features reuse `viewer_criteria` later.
- Operator-side filtering of the catalogue "as a partner sees it".
- F-12 and F-13 and other ledger items, apart from F-08.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Criteria columns, schema, and migration** - Add the criteria columns to `PartnerProfile` and generate Alembic revision `0004`. Add `PartnerCriteria` (read) and `PartnerCriteriaPatch` (operator write) schemas with the validation in Data / contracts, and add tests to `tests/test_partner_criteria.py`. *Done when:*
  - `alembic upgrade head`, `downgrade -1`, then `upgrade head` all succeed. `alembic check` shows no drift.
  - Existing profiles have empty tags and outcodes, `uk_wide = false`, and null centre and radius.
  - pytest passes. It covers outcode entry normalisation and rejection, tag subset and deduplication, the centre-and-radius all-or-none rule, the radius range, and lat/lng ranges.
- [x] **Step 2 - Matching rule and viewer scope** - Add `deal_matches(criteria, deal) -> bool`, `outcode_entry_matches(entry, outcode) -> bool`, `distance_km(lat1, lng1, lat2, lng2) -> float` (haversine) and `async viewer_criteria(db, user) -> PartnerCriteria | None` to `app/visibility.py`. *Done when:* pytest passes with tests covering:
  - empty criteria, which match everything
  - tags only, both overlapping and disjoint
  - geography only: UK-wide, an area entry (`M` matches `M1` and `M20` but not `ME1`), an exact entry (`M1` matches `M1` but not `M11`), and radius inside, outside, and on a deal with no lat/lng
  - tags and geography combined, which require both
  - `distance_km` against a known pair: London (51.5074, -0.1278) to Manchester (53.4808, -2.2426) is about 262 km, give or take 2
- [x] **Step 3 - Enforce visibility and F-08 on deal reads** - In `routers/deals.py`, apply `viewer_criteria` to the list (SQL filters first, then `deal_matches` in Python), to the detail, and to the photo fetch. Out-of-scope deals return `404 deal_not_found`, and out-of-scope photos return `404 photo_not_found`. `to_deal_out` gets an `include_source` flag, which is true only for the operator. *Done when:* pytest passes. Then with curl, after the operator gives Pat (`partner@example.com`) the criteria tags `[retail]` and outcodes `[M]` directly through the API or psql (the UI comes in Step 5):
  - Pat and an investor attributed to Pat see only Manchester retail parade.
  - `GET /deals/{london-office-id}` and its photo URL return 404 for them.
  - The operator and an unattributed investor (`inv2@example.com`) see all three test deals.
  - A partner with empty criteria (`test-person-leeds`) sees all three.
  - `source_reference` is `null` for partner and investor responses, and present for the operator.
  - The existing catalogue filters still narrow the results within the viewer's scope.
- [x] **Step 4 - Operator criteria API** - `GET /partners` rows include `criteria`. Add `PATCH /partners/{user_id}/criteria` (operator only, body `PartnerCriteriaPatch`) returning the row, and include `criteria` in `GET /me/partner-profile`. `PATCH /me/partner-profile` must still reject criteria fields (422, extra forbidden). *Done when:*
  - pytest passes.
  - With curl, the operator sets and clears Pat's criteria, and the partner's deal list changes to match.
  - An invalid outcode entry, a lone `radius_km`, or a radius of 0 returns 422.
  - Partner and investor callers get 403. An unknown user id returns 404.
  - A partner sending `property_type_tags` to `PATCH /me/partner-profile` gets 422.
- [x] **Step 5 - Criteria editor and read-only summary** - Add an "Edit criteria" disclosure to each `/partners` row. It holds property-type checkboxes in a fieldset, an outcodes text input (comma- or space-separated), a UK-wide checkbox, and centre lat/lng plus radius km, with inline errors, Save, and a polite live status. `/profile` gains a read-only "Your specialisms" section showing the types and geography, or "All property types" / "Anywhere in the UK" when empty, and noting that the operator manages it. *Done when:* in the browser:
  - The operator sets Pat to `retail` plus `M`, and sees an inline error for `XYZ1!`.
  - Signed in as Pat, `/deals` shows only Manchester retail parade and `/profile` shows the specialisms.
  - The operator clears the criteria, and Pat sees all deals again.
  - `npm run build` and pytest pass.

## Files / areas

Backend (`backend/`):

- `app/models.py` - criteria columns on `PartnerProfile`
- `alembic/versions/0004_partner_criteria.py` - new
- `app/schemas.py` - `PartnerCriteria`, `PartnerCriteriaPatch`; `PartnerRow.criteria`; `criteria` on the my-profile response
- `app/visibility.py` - new; holds `deal_matches`, `outcode_entry_matches`, `distance_km` and `viewer_criteria`
- `app/routers/deals.py` - scope enforcement, and `to_deal_out(deal, include_source)`
- `app/routers/partners.py` - `PATCH /partners/{user_id}/criteria`; criteria in the list and my-profile responses
- `tests/test_partner_criteria.py`, `tests/test_visibility.py` - new

Frontend (`frontend/app/`):

- `composables/usePartners.ts` - criteria types and `updateCriteria`
- `pages/partners.vue` - criteria editor per row
- `pages/profile.vue` - read-only specialisms
- `pages/deals/[id]/index.vue` - unchanged; it already hides `source_reference` from non-operators, and the API now sends `null`

## Data / contracts

### Columns on `partner_profiles`

| Column | Type | Default | Rule |
| --- | --- | --- | --- |
| `property_type_tags` | `ARRAY(String(32))` | `'{}'` | subset of `PROPERTY_TYPES`, deduplicated, in `PROPERTY_TYPES` order |
| `outcodes` | `ARRAY(String(4))` | `'{}'` | each entry is uppercase and matches `^[A-Z]{1,2}([0-9][0-9A-Z]?)?$`, deduplicated, at most 50 entries |
| `uk_wide` | `Boolean` | `false` | |
| `centre_lat` | `Float` nullable | null | -90 to 90 |
| `centre_lng` | `Float` nullable | null | -180 to 180 |
| `radius_km` | `Float` nullable | null | more than 0 and at most 1000 |

A DB check constraint `ck_partner_profiles_radius_all_or_none` requires the three centre/radius columns to be all null or all set.

### Matching rule (`deal_matches`)

```
tags_ok      = criteria.tags is empty  OR  deal.tags ∩ criteria.tags ≠ ∅
geo_set      = uk_wide OR outcodes non-empty OR radius set
geo_ok       = NOT geo_set
               OR uk_wide
               OR any(outcode_entry_matches(e, deal.outcode) for e in outcodes)
               OR (radius set AND deal has lat/lng AND distance_km(centre, deal) ≤ radius_km)
visible      = tags_ok AND geo_ok
```

- `outcode_entry_matches(entry, outcode)`:
  - An entry of letters only (`M`, `SW`) is an area. It matches when the deal outcode's leading letters equal it exactly, so `M` matches `M1` but not `ME1`.
  - Any other entry must equal the deal outcode exactly.
- Empty criteria in a dimension means unrestricted in that dimension. That is the approved "no criteria = everything" decision, applied per dimension.
- `distance_km` uses haversine with an Earth radius of 6371.0088 km.

### Viewer scope (`viewer_criteria`)

| Viewer | Scope |
| --- | --- |
| operator | `None` (all deals) |
| partner | their own profile's criteria |
| investor with an `investor_attributions` row | that partner's criteria |
| investor without attribution | `None` (all deals, operator direct) |

- The trusted actor is always `get_current_user`. Scope is never taken from the request.
- If an attributed partner somehow has no profile, the investor gets an empty scope: nothing is visible and a warning is logged. This fails closed and should not happen, since every partner has a profile.

### API changes

| Method + path | Change |
| --- | --- |
| `GET /deals` | The viewer's scope is applied after the SQL filters. The order is unchanged. |
| `GET /deals/{id}` | Out of scope returns `404 {"detail":"deal_not_found"}`. |
| `GET /deals/{id}/photos/{photo_id}` | Out of scope returns `404 {"detail":"photo_not_found"}`. |
| All `DealOut` responses | `source_reference` is `null` unless the viewer is the operator (F-08). |
| `GET /partners` | Each row adds `criteria: PartnerCriteria`. |
| `PATCH /partners/{user_id}/criteria` (new) | Operator only. A partial `PartnerCriteriaPatch` returns `200` with the row. Errors: 401, 403, `404 partner_not_found`, 422. |
| `GET /me/partner-profile` | Adds `criteria`, read-only. `PATCH` is unchanged and still forbids extra fields. |

- `PartnerCriteria` = `{property_type_tags, outcodes, uk_wide, centre_lat, centre_lng, radius_km}`.
- `PartnerCriteriaPatch`:
  - Accepts the same fields, all optional.
  - Explicit `null` is allowed only for the centre and radius fields, and clearing them means sending all three as null.
  - Outcode entries are trimmed and uppercased.
  - After the patch is applied, the stored centre and radius must be all set or all null, otherwise 422.

### Frontend

- `/partners` editor:
  - Outcodes are typed as free text and split on commas or whitespace. Validation errors from the API show inline.
  - "Clear criteria" sends empty tags and outcodes, `uk_wide: false`, and nulls for the centre and radius.
- `/profile`: "Your specialisms" lists the types, or "All property types". For location it shows "Anywhere in the UK" or the outcodes, the radius as `{radius} km around {lat}, {lng}`, or "Not set (all locations)". It adds the note "Set by the Deal Marketplace team".

## Testing

`docker compose exec backend pytest` is the gate. The new tests cover:

- criteria validation
- every branch of `deal_matches` and `outcode_entry_matches`
- `distance_km` against a known city pair

`viewer_criteria` and the endpoint enforcement are checked with curl for each role and with psql. The pages are checked in Chrome. Report exactly what ran.

## Notes for the AI

- Filter visibility in Python after SQL. That fits the established scale of tens of deals, keeps one tested implementation, and avoids duplicating the rule in SQL. If scale changes, move it into SQL later.
- `deal_matches` takes plain values (a small dataclass or the Pydantic `PartnerCriteria`, plus the deal's tags, outcode, lat and lng) so its tests need no database.
- An out-of-scope deal must be indistinguishable from a missing one, including for photos. Do not return 403.
- Keep `include_source` a parameter of `to_deal_out`. Do not mutate the ORM object.
- The migration's server defaults must make existing rows valid without a backfill: `'{}'` for the arrays and `false` for `uk_wide`.
- Form a11y as before:
  - property-type checkboxes in a `<fieldset>` with a `<legend>`
  - inputs labelled, and each row's errors linked with `aria-describedby`
  - always-rendered `aria-live` status, and no `aria-live` on `v-if` elements
- Render outcodes and the other criteria with interpolation only.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":12621,"specSha256":"fa61e1136de30a35ced11e6a74a265aa8c49f469613b0545b841305de12c2476","branch":"refs/heads/feature/partner-visibility-rules","head":"74cfc9b18dd51d6b7063726df0e26d2060cb3861","baseRef":"refs/heads/main","baseCommit":"77d5d96bc42d3f5c4cb765fe0f257ba1f52af330","sourceTree":"d35702390870666d92e5bbfdaacb4c3e9b96d842","landing":"local-merge","absentOptional":[]} -->

## Findings

### 4/F-08 [P2] closed - source_reference is returned to every role while the UI treats it as operator-only

**File:** backend/app/routers/deals.py:49
**Found:** 2026-11-28 by /audit independent (scope: current; lens: security)
**Why it matters:** The spec's frontend routes table shows "the source reference for the operator only", and `pages/deals/[id]/index.vue:108` hides it from non-operators. But `to_deal_out` returns `source_reference` to every signed-in user on `GET /deals` and `GET /deals/{id}` (observed: an investor session got the value). `project-overview.md` describes it as the scout-api / sourcing-side id, and coding-standards.md says visibility belongs in the backend, not in hiding items in the frontend. The spec's own `DealOut` contract lists the field without role limits, so the code matches the API table. The spec contradicts itself, which is why this is P2 and not P1.
**Suggested fix:** Make a spec decision. Either (a) omit or null `source_reference` in `to_deal_out` for non-operators, by passing the caller's role into it, or (b) record that the value is not sensitive and drop the "operator only" wording. Option (a) loses no current requirement.
**Decision:** 2026-11-28, user chose (a): `source_reference` is operator-only in the API (null for partners and investors). Not yet implemented.
**Resolution:** Fixed in feature 4 (partner visibility rules), Step 3. `to_deal_out(deal, include_source)` in `backend/app/routers/deals.py` returns `source_reference` only when the viewer is the operator; list and detail pass `user.role == Role.operator`, and the operator-only create and update responses pass `True`. Checked with curl: partner and investor responses had `source_reference: null` (Manchester detail and all list rows), and the operator got `SC-77` on London office.
Closed 2026-11-28 by independent review (scope: current; lenses: quality, security, performance, tests) of 77d5d96..74cfc9b. backend/app/routers/deals.py:50 nulls `source_reference` unless `include_source`. Only the operator passes it: list :92, detail :107, operator-only create :120 and update :136. No other `DealOut` producer exists in `app/`. Re-checked with curl: partner, attributed investor and unattributed investor (inv2) got `null` on list and detail, and the operator got `SC-77`. The repair introduced no new defect.

## Independent review

**Status:** passed
**Target commit:** 74cfc9b18dd51d6b7063726df0e26d2060cb3861
**Base commit:** 77d5d96bc42d3f5c4cb765fe0f257ba1f52af330
**Base ref:** main
**Spec hash:** fa61e1136de30a35ced11e6a74a265aa8c49f469613b0545b841305de12c2476
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-28T03:08:07Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-28T03:10:39Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `77d5d96bc42d3f5c4cb765fe0f257ba1f52af330..74cfc9b18dd51d6b7063726df0e26d2060cb3861` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD = target, merge base = base, spec hash matches, only review.md and findings.md differ)
- `docker compose exec backend pytest`: pass (125 passed)
- `docker compose exec backend alembic current`: pass (0004 head)
- `docker compose exec backend alembic check`: pass (no new upgrade operations)
- curl role matrix against the running stack (operator, partner@example.com, attributed investor a1795833104, unattributed inv2, anonymous): pass
- Read-only psql queries on `investor_attributions` and `partner_profiles` (constraint, defaults, rows): pass
- `npm run build`: not run (it writes build output into the checkout, and Check was not required)

### Evidence

- Pat set to tags `[retail]` plus outcodes `[m]` (stored as `M`): Pat and the attributed investor list only Manchester retail parade. Operator and inv2 list all three deals.
- Out-of-scope London office detail returns `404 deal_not_found`, the same as a random UUID. Photo under an out-of-scope deal, a mismatched deal, or a missing deal returns `404 photo_not_found`. With Pat set to `[office]`, the Manchester photo and detail returned 404 for Pat and the attributed investor.
- Radius rule: 10 km around Manchester hid every deal (only London office has lat/lng). 5 km around central London showed only London office.
- Catalogue filters still narrow results inside the scope (`property_type=industrial` returns an empty list for Pat; `outcode=SW` returns London office for inv2).
- F-08: `source_reference` is null for partner and investors on list and detail, and `SC-77` for the operator. No other `DealOut` producer exists.
- Criteria API: invalid outcode, lone radius, radius 0, partial-null radius, null tags, extra field and string tags each return 422. Partner and investor callers get 403, anonymous 401, and an unknown, operator or investor user id gets 404. `PATCH /me/partner-profile` with `property_type_tags` returns 422. Clearing restores all deals for Pat.
- DB: `ck_partner_profiles_radius_all_or_none` is present with the specified definition. Array and boolean server defaults are `'{}'` and `false`. Pat's criteria were restored to empty after testing.
- Frontend code reviewed: CriteriaEditor fieldsets and legends, labelled inputs, `aria-describedby` errors, always-rendered `aria-live` status, interpolation only. Profile summary matches the Data/contracts wording.

### Findings

- F-08 [P2] closed (re-reviewed against the new code). No new findings.

### Remaining risk

- Visibility enforcement (`viewer_criteria` and the three deal read endpoints) has no automated regression test. The project has no DB or HTTP test harness, and the spec chose curl evidence. Later features that reuse `viewer_criteria` (reservations, recommend) should add endpoint tests once a harness exists.
- Photos are served with `Cache-Control: private, max-age=3600`, so a viewer whose scope narrows can still see an already-cached photo in their own browser for up to an hour.
- `npm run build` and the browser flow from Step 5 were not run in this review. Frontend changes were reviewed by reading the code only.
- The migration downgrade/upgrade cycle was not exercised, because downgrades were out of bounds here. `alembic check` and the live schema match the model.

## Try it now

Run or do:

1. Sign in as `op@example.com`, open http://localhost:3000/partners, expand **Edit criteria** on the `partner@example.com` row, tick **retail**, enter `M` in outcodes, and click **Save criteria**.
2. Sign in as `partner@example.com` and open http://localhost:3000/deals.

Expected:

Step 1 shows "Criteria saved." and the row summary reads "retail" / "M". Step 2 lists only **Manchester retail parade**, and `/profile` shows "Your specialisms: retail / M".

This proves:

Operator-set partner criteria restrict, server-side, which deals that partner sees.
