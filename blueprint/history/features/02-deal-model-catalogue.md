# Feature: Deal model & catalogue

**From build-plan:** feature 2
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/deal-model-catalogue`

## Goal

Give the operator a way to create, edit, and delete deals with uploaded photos, and give every signed-in user a filterable deal catalogue with a detail page. This is the `Deal` shape that reservations, visibility rules, attribution, and re-analysis build on.

## In scope

- `Deal` and `DealPhoto` models plus migration `0002`.
- A fixed property-type tag list in code.
- Operator-only deal create, edit, and delete.
- Operator-only photo upload and delete. Files are stored on local disk in a Docker volume and served only to signed-in users.
- Catalogue list for every signed-in role, with filters: property type, price range, minimum yield, status, and outcode prefix.
- Deal detail page for every signed-in role.
- Frontend pages for the list, detail, new, and edit views, plus a Deals link on `/`.
- pytest tests for the new pure logic.

## Out of scope

- Partner and investor visibility rules (feature 4). Until then every signed-in user sees every deal; this is the approved interim behaviour.
- Status changes and the "Reserve for 72 hours" CTA (feature 5). New deals are `available`, and status is shown read-only.
- The "needs re-analysis" flag and analysis versions (feature 11). Import from scout-api (feature 12).
- Geocoding postcodes. lat/lng are entered by hand and are optional.
- Image resizing or thumbnails, photo reordering, and a production storage service.
- Pagination (tens of deals).

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Deal models, tags, and migration** - Add `PROPERTY_TYPES` in `app/deals.py`, the `DealStatus` enum, and the `Deal` and `DealPhoto` models (Data / contracts). Generate and tidy Alembic revision `0002`. Downgrade drops both tables and the `deal_status` enum. *Done when:* `docker compose exec backend alembic upgrade head`, then `downgrade -1`, then `upgrade head` all succeed. `alembic check` reports no drift, and `\dt` lists `deals` and `deal_photos`.
- [x] **Step 2 - Deal schemas and validation, with tests** - Add `DealIn`, `DealOut`, `DealPhotoOut`, and `DealFilters` to `app/schemas.py`, with the validation rules in Data / contracts. Add `tests/test_deal_schemas.py`. *Done when:* `docker compose exec backend pytest` passes, including tests for:
  - outcode normalisation and rejection
  - tags must be a non-empty subset of `PROPERTY_TYPES`, deduplicated
  - lat and lng given together or not at all
  - yield bounds and 2 decimal places
  - price must be at least 1
  - filter min greater than max is rejected
- [x] **Step 3 - Deal CRUD and catalogue API** - Add `app/routers/deals.py` with `GET /deals` (filters), `GET /deals/{id}`, `POST /deals`, `PATCH /deals/{id}`, and `DELETE /deals/{id}`, and register it. Put filter construction in a pure function `deal_filter_conditions(filters)` in `app/deals.py`. Add tests in `tests/test_deal_filters.py` that compile the conditions to SQL and assert their shape. *Done when:*
  - pytest passes.
  - With curl as the operator: create returns 201 with `status: available`, patch updates fields and `updated_at`, and delete returns 204 so a later GET returns 404.
  - As an investor and as a partner: `GET /deals` and `GET /deals/{id}` return 200, and POST, PATCH, and DELETE return 403.
  - Anonymous requests return 401.
  - Each filter narrows results as specified, and invalid filter values return 422.
- [x] **Step 4 - Photo upload, serving, and cleanup** - Add `python-multipart` (pinned) and the `UPLOAD_DIR` setting. Add an `uploads` named volume mounted at `/data/uploads` with `UPLOAD_DIR=/data/uploads` in Compose. Add `detect_image_type(head: bytes)` in `app/deals.py`, with tests. Add `POST /deals/{id}/photos`, `GET /deals/{id}/photos/{photo_id}`, and `DELETE /deals/{id}/photos/{photo_id}`. Deleting a deal also removes its photo files. *Done when:*
  - pytest passes, including tests for JPEG, PNG, and WebP detection and for rejecting other bytes.
  - With curl as the operator: uploading a PNG returns 201, and the photo appears in `GET /deals/{id}` as `photos[].url`.
  - Fetching that URL with an investor cookie returns the image with the right `Content-Type`; without a cookie it returns 401.
  - A `.txt` renamed to `.png` returns 415, and a file over 10 MB returns 413.
  - Deleting the photo or the deal removes the file from `/data/uploads`, checked with `docker compose exec backend ls /data/uploads`.
- [x] **Step 5 - Catalogue and detail pages** - Add `app/composables/useDeals.ts` (types and API calls), `app/pages/deals/index.vue`, and `app/pages/deals/[id]/index.vue` (a folder route, so the edit page is not nested inside it), and add a Deals link on `/`. Filters live in the URL query and are applied on submit; Clear resets them. *Done when:* in the browser, a signed-in investor opens `/deals` and sees deal cards with first photo (or a placeholder), title, price in £, yield %, status badge, tags, and outcode. Setting each filter updates the URL and the list. No matches shows "No deals match these filters" with a Clear button. Opening a card shows the detail page with all photos, key metrics, tags, location, and the analysis summary. An unknown deal id shows "Deal not found". `npm run build` passes.
- [x] **Step 6 - Operator deal management pages** - Add `app/components/DealForm.vue`, `app/pages/deals/new.vue`, and `app/pages/deals/[id]/edit.vue` (the edit page also manages photos). Add operator-only "New deal" on the list and "Edit" and "Delete" on the detail page. Delete uses an in-page confirmation, not `window.confirm`. The global middleware redirects non-operators away from `/deals/new` and `/deals/*/edit`. *Done when:* in the browser, the operator creates a deal (field errors show inline for invalid input), uploads two photos, removes one, edits the price and sees it on the detail page, then deletes the deal after confirming and lands on `/deals` without it. An investor never sees the operator controls, and visiting `/deals/new` redirects them to `/deals`. `npm run build` and pytest pass.

## Files / areas

Backend (`backend/`):

- `requirements.txt` - add pinned `python-multipart`
- `app/deals.py` - new. Holds `PROPERTY_TYPES`, `deal_filter_conditions`, `detect_image_type`, and photo path helpers.
- `app/models.py` - add `DealStatus`, `Deal`, `DealPhoto`
- `app/schemas.py` - add the deal schemas
- `app/config.py` - add `upload_dir`
- `app/routers/deals.py` - new; register it in `app/main.py`
- `alembic/versions/0002_deals.py` - new
- `tests/test_deal_schemas.py`, `tests/test_deal_filters.py`, `tests/test_image_type.py` - new

Frontend (`frontend/app/`):

- `composables/useDeals.ts` - new
- `components/DealForm.vue` - new
- `pages/deals/index.vue`, `pages/deals/[id]/index.vue`, `pages/deals/new.vue`, `pages/deals/[id]/edit.vue` - new
- `pages/index.vue` - add Deals link
- `middleware/auth.global.ts` - operator-only guard for the new and edit routes

Root:

- `docker-compose.yml` - `uploads` volume, `UPLOAD_DIR`
- `AGENTS.md` - note where uploads live

## Data / contracts

### Property types (fixed, `app/deals.py`)

`retail`, `office`, `industrial`, `mixed-use`, `leisure`, `hospitality`, `land`. This is the only accepted vocabulary for deal tags. Feature 4 reuses it for partner tags. Changing it later needs a data migration for existing deals.

### Tables

- **deals**
  - `id` - uuid v4, generated in Python.
  - `title` - str 200, not null.
  - `price_pence` - bigint, not null, at least 1.
  - `yield_pct` - Numeric(5,2), not null, from 0 to 100.
  - `analysis_summary` - text, not null, default `''`.
  - `status` - enum `deal_status` (`available|reserved|sold`), not null, server default `available`.
  - `property_type_tags` - Postgres `ARRAY(String(32))`, not null, non-empty.
  - `outcode` - str 4, not null, uppercase, indexed.
  - `lat`, `lng` - float, nullable.
  - `source_reference` - str 100, nullable, not unique.
  - `created_by_id` - fk users, not null.
  - `created_at` - timestamptz, server default `now()`.
  - `updated_at` - timestamptz, server default `now()`, set to `now()` on every update.
- **deal_photos**
  - `id` - uuid v4.
  - `deal_id` - fk deals, `ON DELETE CASCADE`, indexed.
  - `filename` - str 64. Server-generated `<uuid>.<ext>`; the client's filename is never used.
  - `content_type` - str 32, one of `image/jpeg|image/png|image/webp`.
  - `created_at` - timestamptz.
  - Photo order is `created_at` ascending, and the first photo is the card image.

### Validation (`DealIn`, used for create; PATCH accepts the same fields, all optional)

- `title`: trimmed, 1 to 200 characters.
- `price_pence`: int, at least 1. The UI takes whole pounds and multiplies by 100.
- `yield_pct`: decimal from 0 to 100 with at most 2 decimal places.
- `property_type_tags`: non-empty list whose items are all in `PROPERTY_TYPES`. Stored deduplicated, in `PROPERTY_TYPES` order.
- `outcode`: trimmed and uppercased, must match `^[A-Z]{1,2}[0-9][0-9A-Z]?$` (for example `M1`, `SW1A`, `B33`).
- `lat` from -90 to 90 and `lng` from -180 to 180. Both must be present or both absent; a PATCH must also leave the stored pair consistent.
- `analysis_summary`: at most 10,000 characters. Defaults to `''`.
- `source_reference`: trimmed, at most 100 characters. Empty becomes null.
- `status` is not writable in this feature.

### API

Errors use FastAPI's `{"detail": ...}`, and validation errors return 422. "Signed in" means `get_current_user`. "Operator" means `require_roles(Role.operator)`.

| Method + path | Auth | Request | Success | Errors |
| --- | --- | --- | --- | --- |
| `GET /deals` | signed in | query `DealFilters` | `200 [DealOut]`, newest first | 401, 422 |
| `GET /deals/{id}` | signed in | - | `200 DealOut` | 401, `404 {"detail":"deal_not_found"}` |
| `POST /deals` | operator | `DealIn` | `201 DealOut` | 401, 403, 422 |
| `PATCH /deals/{id}` | operator | partial `DealIn` | `200 DealOut` | 401, 403, 404, 422 |
| `DELETE /deals/{id}` | operator | - | `204`; rows deleted, then files removed | 401, 403, 404 |
| `POST /deals/{id}/photos` | operator | multipart `file` | `201 DealPhotoOut` | 401, 403, 404, `413 {"detail":"file_too_large"}` (over 10 MB), `415 {"detail":"unsupported_image"}`, `409 {"detail":"too_many_photos"}` (more than 20 per deal) |
| `GET /deals/{id}/photos/{photo_id}` | signed in | - | `200` file with its stored `Content-Type` and `Cache-Control: private, max-age=3600` | 401, 404 |
| `DELETE /deals/{id}/photos/{photo_id}` | operator | - | `204`; row then file removed | 401, 403, 404 |

- `DealOut` = `{id, title, price_pence, yield_pct, analysis_summary, status, property_type_tags, outcode, lat, lng, source_reference, photos: [DealPhotoOut], created_at, updated_at}`.
- `yield_pct` serialises as a string with 2 decimal places (Pydantic `Decimal`), for example `"6.50"`.
- `DealPhotoOut` = `{id, url, content_type}`, where `url` is the API path `/deals/{deal_id}/photos/{photo_id}` (relative to `apiBase`).
- `DealFilters` (all optional query params):
  - `property_type`: one of `PROPERTY_TYPES`; matches when the deal's tags contain it.
  - `min_price_pence` / `max_price_pence`: int, at least 0, inclusive. 422 if min is greater than max.
  - `min_yield`: decimal from 0 to 100, inclusive.
  - `status`: `available|reserved|sold`.
  - `outcode`: case-insensitive prefix match on the stored outcode. Trimmed, 1 to 4 alphanumeric characters, otherwise 422.
- Upload handling:
  - Read at most 10 MB + 1 byte. Anything longer returns 413.
  - Detect the type from the leading bytes only (JPEG `FF D8 FF`, PNG `89 50 4E 47 0D 0A 1A 0A`, WebP `RIFF....WEBP`). The client's content type and filename are ignored.
  - Write to `UPLOAD_DIR/<deal_id>/<uuid>.<ext>`, then insert the row. If the insert fails, remove the file.
  - Paths are built only from server-generated UUIDs, never from client input.
- Deleting a deal or photo deletes the rows in the transaction and commits first, then removes the files. A failure to remove a file is logged, not returned, so the database is never left pointing at missing files.

### Frontend routes

| Route | Access | Behaviour |
| --- | --- | --- |
| `/deals` | signed in | Filter form, synced to the URL query, and the card grid. While loading it shows "Loading deals..." With no deals at all it shows "No deals yet". When filters match nothing it shows "No deals match these filters" and Clear. On an unexpected error it shows the generic message. The operator also sees "New deal". |
| `/deals/[id]` | signed in | Photos, a metrics block (price, yield, status badge), tags, outcode, lat/lng when present, the analysis summary, and the source reference for the operator only. 404 shows "Deal not found" with a link to `/deals`. The operator sees Edit and Delete with an in-page confirmation. |
| `/deals/new` | operator (others go to `/deals`) | `DealForm` in create mode. On success it goes to `/deals/[id]/edit` so photos can be added. |
| `/deals/[id]/edit` | operator (others go to `/deals`) | `DealForm` in edit mode, plus a photo grid with upload (`accept="image/jpeg,image/png,image/webp"`) and remove. Shows upload progress or disabled state and per-upload errors. |

## Testing

`docker compose exec backend pytest` is the gate for logic-bearing steps (Steps 2 to 4). The new tests cover:

- schema validation and normalisation
- filter conditions compiled to SQL
- image type detection

Steps 3 and 4 are also checked with curl as operator, partner, investor, and anonymous, using magic-link sessions from Mailpit as in feature 1. Steps 5 and 6 are checked in the browser with Claude in Chrome when it is available, plus `npm run build`. Report exactly what ran.

## Notes for the AI

- Render all deal text (title, summary, tags, source reference) with Vue interpolation only, never `v-html`. Show the summary with `whitespace-pre-line`.
- Format prices with `Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', maximumFractionDigits: 0 })` from `price_pence / 100`. Show yield as `{yield_pct}%`.
- `<img>` tags load photo URLs from `apiBase`. The session cookie is sent because localhost:3000 and localhost:8000 are same-site. Use `alt="{title} photo {n}"` and `loading="lazy"`.
- Use FastAPI `UploadFile` and stream-read in chunks to enforce the size limit; don't trust the `Content-Length` header alone. Write files with stdlib calls inside `run_in_threadpool`. Don't add a new async file library.
- The ARRAY tag filter uses `Deal.property_type_tags.any(value)` (or `.contains([value])`). The outcode prefix uses `Deal.outcode.startswith(value.upper())`.
- `updated_at`: set explicitly in the PATCH handler (`deal.updated_at = func.now()`) rather than relying on an ORM `onupdate` you can't see.
- Form a11y as in feature 1: labels on every input, the tag checkboxes inside a `<fieldset>` with a `<legend>`, and field errors linked with `aria-describedby` and announced with `role="alert"`. Map 422 `loc` paths to field errors.
- Keep the tag list in one place on the frontend (`useDeals.ts`), matching the backend list exactly.
- Uploaded files live in the `uploads` Docker volume. `docker compose down -v` deletes them. Note this in AGENTS.md.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":15544,"specSha256":"1cd9f63edda60b8139ad7c92513f7a475d5ada42489415074e293275d42b71d8","branch":"refs/heads/feature/deal-model-catalogue","head":"4177e6ebc2777c5dd78f90f05f41dbd15ecc7b0e","baseRef":"refs/heads/main","baseCommit":"67a3bf8a00e07d621c5b9887e7bdf3c65c2bc61f","sourceTree":"9de84b4424a7b92f1f3d0abed57373913c91e93a","landing":"local-merge","absentOptional":[]} -->

## Findings

No findings were resolved by this feature. F-07, F-08, and F-09 (raised in its independent review) remain open in the live ledger.

## Independent review

**Status:** passed
**Target commit:** 4177e6ebc2777c5dd78f90f05f41dbd15ecc7b0e
**Base commit:** 67a3bf8a00e07d621c5b9887e7bdf3c65c2bc61f
**Base ref:** main
**Spec hash:** 1cd9f63edda60b8139ad7c92513f7a475d5ada42489415074e293275d42b71d8
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-28T00:05:06Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-28T00:08:48Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `67a3bf8a00e07d621c5b9887e7bdf3c65c2bc61f..4177e6ebc2777c5dd78f90f05f41dbd15ecc7b0e` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, merge base, and spec hash match; only review.md differed)
- `docker compose exec backend pytest`: pass (38 passed, 1 third-party deprecation warning)
- `docker compose exec backend alembic check`: pass (no new upgrade operations; current 0002 head)
- curl against the running API as operator, partner, investor, and anonymous: pass for the spec matrix (deal CRUD, roles, filters, photo upload/serve/delete, file cleanup)
- `npm run build` (frontend): unavailable (not run; it would write build output into the checkout, which this reviewer may not modify)
- Browser walkthrough of Steps 5 and 6: unavailable (not run in this review)

### Evidence

- Reviewed the full `67a3bf8..4177e6e` delta (22 files) except review.md/findings.md: backend models, migration 0002, schemas, `app/deals.py`, `app/routers/deals.py`, config, compose, the three new test files, and the frontend composable, DealForm, middleware, and the four deal pages.
- API: operator create returned 201 with `status: available` and `yield_pct: "6.50"`. PATCH updated price and `updated_at`, rejected a lone `lat` and `status` with 422. Partner and investor got 200 on list/get and 403 on POST/PATCH/DELETE. Anonymous got 401.
- Filters: outcode prefix (case-insensitive), property_type, and min_yield narrowed results. Inverted price range, bad status, unknown param, and `%`/`_` outcodes returned 422.
- Photos: PNG upload returned 201 regardless of the client content type. Text renamed to `.png` returned 415, 10 MB + 1 byte returned 413, and exactly 10 MB returned 201. Investor GET returned `image/png` with `Cache-Control: private, max-age=3600`; anonymous got 401. Photo delete and deal delete removed the files and rows (checked with `ls /data/uploads` and psql).
- Observed that 100 MB bodies from anonymous and investor clients were fully uploaded before the 401/403 (F-07), and that the investor API response includes `source_reference` (F-08).
- Test data created by this review (one deal, two photos) was deleted.

### Findings

- F-07 [P2] open - upload bodies are fully received and spooled before auth and the size cap
- F-08 [P2] open - `source_reference` returned to every role while the UI shows it operator-only (spec inconsistency)
- F-09 [P3] open - new aria-live regions inserted with v-if in the deal pages
- No P0 or P1 findings. Prior F-02, F-04, F-05, F-06 were not re-examined and are unchanged.

### Remaining risk

- `npm run build` was not run by this reviewer, so the frontend build is unverified here.
- The browser flows for Steps 5 and 6 (filters in the URL, cards, operator create/edit/upload/delete, investor redirect from `/deals/new`) were not exercised in a browser. Only the code was read and the client-side middleware logic inspected.
- No frontend typecheck or lint command is configured.
- The 20-photo cap is checked before the insert without a lock, so concurrent uploads could exceed it (theoretical, not reproduced).

## Try it now

Run or do:

1. Sign in as `op@example.com` (request a link at http://localhost:3000/login and open it from Mailpit at http://localhost:8025).
2. Open http://localhost:3000/deals, set **Property type** to `retail`, and click **Apply filters**.

Expected:

Only the **Manchester retail parade** card is listed (£440,000, Yield 7.25% · M1, `available`, with its uploaded photo). The address bar shows `?property_type=retail`, and **New deal** appears at the top right.

This proves:

Catalogue filtering runs server-side, stays in the URL, and an operator-uploaded photo is served on the card.
