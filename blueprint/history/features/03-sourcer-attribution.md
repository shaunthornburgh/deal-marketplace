# Feature: Sourcer attribution

**From build-plan:** feature 3
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/sourcer-attribution`

## Goal

Every partner gets a personal landing page at `/s/{slug}`. Visitors can request an invite there, and doing so marks them with an attribution cookie. When an investor account is created, it is permanently linked to the partner who brought them in. That link drives the 1% partner fee in later features.

## In scope

- `PartnerProfile` (slug, display name, bio):
  - Created automatically when a partner accepts their invite.
  - Backfilled for existing partners in the migration.
- Public landing page `/s/{slug}`:
  - Shows the partner's name and bio.
  - Sets a 30-day attribution cookie for signed-out visitors. The first partner visited wins.
  - Offers a "Request an invite" form (name, email, phone).
- Access requests:
  - The owning partner sees their pending requests on `/invites`.
  - Approve sends the normal investor invite email. Dismiss hides the request.
- Permanent first-touch attribution, created at the moment an investor account is created by accepting an invite. The partner is resolved in this order:
  1. The invite came from an access request: that request's partner, source `landing_page`.
  2. Otherwise the invite was sent by a partner: that partner, source `invite`.
  3. Otherwise a valid attribution cookie: the cookie's partner, source `landing_page`.
  4. Otherwise no attribution (operator direct).
- Partner "My profile" page: edit display name and bio, and see and copy the landing link.
- Operator `/partners` page: list partners and change a partner's slug.
- pytest tests for slug generation, slug and phone validation, and attribution resolution.

## Out of scope

- Personal invite link, QR code, share sheet, invite activity (feature 7). Recommend/send (feature 8), whose attribution source `recommend_send` is defined in the enum now but not produced.
- Fee records and the sourcer dashboard (features 9 and 10). Deal-sale attribution (feature 5 onwards).
- Partner tags and geography (feature 4).
- Re-attribution, operator reassignment, and attribution for partners or operators. Only investors are attributed, once.
- Email notifications to partners about new requests. Rate limiting or CAPTCHA on the public form.
- Profile photos. Old-slug redirects after a slug change.
- F-08 (`source_reference` visibility), which is a separate fix.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Models, slug helper, and migration** - Add `app/partners.py` with `slugify_name`, `SLUG_RE`, `pick_unique_slug`, an async `unique_slug(db, base)` wrapper, and `PHONE_RE`. Add the `PartnerProfile`, `AccessRequest`, `AccessRequestStatus`, `InvestorAttribution`, and `AttributionSource` models, plus `Invite.access_request_id`. Add Alembic revision `0003`, which:
  - creates the tables and enums and the new invite column
  - backfills a `partner_profiles` row for every existing partner, using inline SQL and Python slug logic matching `slugify_name` with numeric suffixes for clashes
  - drops all of it on downgrade

  *Done when:*
  - `alembic upgrade head`, `downgrade -1`, then `upgrade head` all succeed, and `alembic check` shows no drift.
  - `partner@example.com` has a profile with slug `pat-partner`.
  - `tests/test_partners.py` passes. It covers slugify (accents, punctuation, long names, empty or too-short names), `pick_unique_slug` suffixes, and the slug and phone regexes.
- [x] **Step 2 - Attribution and profile on invite acceptance** - Add a pure `resolve_attribution(role, request_partner_id, inviter_id, inviter_role, cookie_partner_id) -> (partner_id, source) | None` in `app/partners.py`, with tests. In `accept_invite`, in the same transaction as the user insert:
  - partners get a `PartnerProfile` (slug from their name)
  - investors get an `InvestorAttribution` from `resolve_attribution`. A cookie partner counts only if that user exists and is a partner.
  - the `ref_partner` cookie is cleared on the response

  *Done when:*
  - pytest passes, with every branch of `resolve_attribution` tested.
  - With curl: a partner-sent invite accepted by a new investor gives source `invite` to that partner.
  - An operator-sent investor invite accepted with a `ref_partner` cookie gives source `landing_page` to the cookie's partner.
  - An operator-sent invite with no cookie gives no row.
  - An operator-invited new partner gets a profile.
  - The `investor_attributions` rows are checked with `psql`.
- [x] **Step 3 - Public landing and access-request API** - Add `app/routers/landing.py`:
  - `GET /landing/{slug}`: public. Returns the profile, and sets the `ref_partner` cookie only when the caller has no valid session and no `ref_partner` cookie.
  - `POST /landing/{slug}/access-requests`: public.

  Extract the invite-sending code in `routers/invites.py` into `issue_invite(db, inviter, email, role, access_request_id=None)`, with no change in behaviour. Add `app/routers/access_requests.py` with:
  - `GET /access-requests`: owning partner only, pending first.
  - `POST /access-requests/{id}/approve`: issues an investor invite with `access_request_id`.
  - `POST /access-requests/{id}/dismiss`.

  *Done when:*
  - pytest passes.
  - The landing page returns 200 with the profile and `Set-Cookie: ref_partner` for an anonymous caller. No cookie is set when one already exists or when the caller is signed in. An unknown slug returns 404.
  - A valid request returns 202. A duplicate pending request returns the same 202 with no new row. An existing user's email returns the same 202 with no row. Invalid fields return 422.
  - The partner sees only their own requests. Another partner gets 404 on approve. The operator and investors get 403 on the list.
  - Approve sends an invite email (checked in Mailpit). Accepting it creates an investor attributed `landing_page` to that partner.
  - Approving twice returns 409 `request_not_pending`. Approving when the email now has a user or a pending invite returns 409 with the existing codes.
  - Dismiss sets status `dismissed`.
  - Feature 1 invite flows still pass a smoke check.
- [x] **Step 4 - Profile and partner-management API** - Add `app/routers/partners.py` with:
  - `GET /me/partner-profile` and `PATCH /me/partner-profile` (partner only; `display_name`, `bio`)
  - `GET /partners` (operator only)
  - `PATCH /partners/{user_id}` (operator only; `slug`)

  *Done when:*
  - pytest passes.
  - With curl: the partner updates their bio, and `GET /landing/{slug}` shows it.
  - The operator changes the slug. The old slug returns 404 and the new one 200. A taken slug returns 409 `slug_taken`, and a malformed slug returns 422.
  - Investors and partners get 403 on `/partners`. The operator and investors get 403 on `/me/partner-profile`.
- [x] **Step 5 - Landing page and access-request UI** - Make `/s/` routes public in `auth.global.ts`. Add `app/pages/s/[slug].vue`: the partner name, the bio (`whitespace-pre-line`), and for signed-out visitors the "Request an invite" form (name, email, phone) with inline errors and a success message. Add an "Access requests" section to `/invites`, for partners only, with Approve and Dismiss per request and its own loading, empty, and error states. *Done when:* in the browser:
  - A signed-out visitor opens `/s/pat-partner`, sees the profile, and gets the `ref_partner` cookie on `localhost:8000`.
  - Submitting with an invalid phone shows an inline error. A valid submission shows "Thanks, Pat Partner will be in touch."
  - Signed in as the partner, `/invites` lists the request. Approve sends the invite and the request leaves the pending list, and Dismiss works on a second request.
  - An unknown slug shows "This page doesn't exist".
  - `npm run build` passes.
- [x] **Step 6 - My profile and operator partners pages** - Add `app/pages/profile.vue` (partner only: display name, bio, landing URL with Copy) and `app/pages/partners.vue` (operator only: table with an inline slug edit per row and per-row errors). Add links on `/` for "My profile" (partners) and "Partners" (operator), and role guards in `auth.global.ts` (others redirect to `/`). *Done when:* in the browser:
  - The partner edits their bio and sees it on `/s/{slug}`.
  - The operator changes a slug on `/partners` and sees an inline error for a taken or invalid slug.
  - An investor visiting `/profile` or `/partners` is redirected to `/`.
  - `npm run build` and pytest pass.
- [x] **Step 7 - Repair review findings F-10 and F-11** - Independent review of `c3b1dc2` raised two findings, fixed here:
  - **F-10 (P1):** the public access-request insert fails with 500 once Postgres switches to a generic plan, because `index_where` binds `status` as a parameter and the partial unique index no longer matches. Build the insert in a small function `access_request_insert(partner_id, payload)` in `routers/landing.py`, using `index_where=text("status = 'pending'")` (the exact predicate from `models.py`).
  - **F-11 (P3):** remove `aria-live` from the `v-if` "Loading..." paragraphs in `s/[slug].vue` and `profile.vue`, and give the bio error an id that the textarea's `aria-describedby` references when it is set.

  *Done when:*
  - pytest passes, including a new test that compiles `access_request_insert` for PostgreSQL and asserts that the `ON CONFLICT` clause has the literal `WHERE status = 'pending'` with no bound status parameter.
  - 20 consecutive `POST /landing/pat-partner/access-requests` calls with fresh emails all return 202 and create 20 rows.
  - A repeated pending email still returns 202 with no new row.
  - `npm run build` passes.

## Files / areas

Backend (`backend/`):

- `app/partners.py` - new. Holds the slug helpers, `PHONE_RE`, and `resolve_attribution`.
- `app/models.py` - `PartnerProfile`, `AccessRequest`, `AccessRequestStatus`, `InvestorAttribution`, `AttributionSource`, and `Invite.access_request_id`
- `app/schemas.py` - landing, access-request, and profile schemas
- `app/routers/landing.py`, `app/routers/access_requests.py`, `app/routers/partners.py` - new; register them in `app/main.py`
- `app/routers/invites.py` - extract `issue_invite`; profile and attribution in `accept_invite`
- `app/security.py` - `REF_COOKIE = "ref_partner"`, `REF_COOKIE_TTL = timedelta(days=30)`
- `alembic/versions/0003_partner_attribution.py` - new
- `tests/test_partners.py` - new

Frontend (`frontend/app/`):

- `middleware/auth.global.ts` - public `/s/`; guards for `/profile` and `/partners`
- `pages/s/[slug].vue`, `pages/profile.vue`, `pages/partners.vue` - new
- `pages/invites.vue` - Access requests section
- `pages/index.vue` - My profile and Partners links
- `composables/usePartners.ts` - new; types and API calls

## Data / contracts

### Tables

- **partner_profiles**
  - `user_id` - pk, fk users `ON DELETE CASCADE`.
  - `slug` - str 50, unique, must match `SLUG_RE`.
  - `display_name` - str 100, not null. Defaults to the user's name.
  - `bio` - text, not null, default `''`, max 1,000 characters.
  - `created_at`, `updated_at` - timestamptz.
- **access_requests**
  - `id` - uuid v4.
  - `partner_id` - fk users, indexed.
  - `name` - str 100.
  - `email` - str 320, trimmed and lowercased.
  - `phone` - str 20, trimmed.
  - `status` - enum `access_request_status` (`pending|approved|dismissed`), default `pending`.
  - `created_at`, plus `decided_at` (nullable).
  - A partial unique index on `(partner_id, email) WHERE status = 'pending'` allows one pending request per partner and email.
- **investor_attributions**
  - `investor_id` - pk, fk users. One row per investor ever; this is the permanence guarantee.
  - `partner_id` - fk users, indexed.
  - `source` - enum `attribution_source` (`landing_page|invite|recommend_send`).
  - `created_at`.
- **invites** - add `access_request_id` (fk access_requests, nullable).

### Slugs

- `slugify_name`:
  - NFKD-normalise and drop non-ASCII, then lowercase.
  - Replace each run of non-alphanumerics with `-` and trim the hyphens.
  - Cut to 50 characters at most, without a trailing hyphen.
  - Anything shorter than 3 characters becomes `partner`.
- `pick_unique_slug(base, taken)` appends `-2`, `-3`, and so on (still at most 50 characters) until the slug is unused.
- `SLUG_RE` = `^[a-z0-9]+(?:-[a-z0-9]+)*$`, with a length of 3 to 50.

### Cookie

- `ref_partner` holds the partner's user id (a uuid string).
- Flags: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` 30 days, and `Secure` from `COOKIE_SECURE`.
- Set by `GET /landing/{slug}` only when the caller has no valid session and no `ref_partner` cookie. The first partner visited wins for 30 days.
- Read only in `accept_invite`. Ignored unless it parses as a uuid of an existing partner. Cleared on that response.
- Not signed. The worst a tampered value can do is pick a different real partner, which equals visiting that partner's page. That is acceptable for trusted, invite-only users.

### API

Errors use `{"detail": ...}`, and validation errors return 422.

| Method + path | Auth | Request | Success | Errors |
| --- | --- | --- | --- | --- |
| `GET /landing/{slug}` | public | - | `200 {slug, display_name, bio}` (+ cookie as above) | `404 partner_not_found` |
| `POST /landing/{slug}/access-requests` | public | `{name, email, phone}` | `202 {"detail": "Thanks, we've passed your details on."}` for any valid input | 404, 422 |
| `GET /access-requests` | partner | - | `200 [AccessRequestOut]`, pending first, then newest first | 401, 403 |
| `POST /access-requests/{id}/approve` | owning partner | - | `201 InviteOut`; the request becomes `approved` with `decided_at` | 401, 403, 404 (not theirs or missing), `409 request_not_pending`, `409 user_exists`, `409 invite_pending`, `502 email_failed` (request stays pending) |
| `POST /access-requests/{id}/dismiss` | owning partner | - | `200 AccessRequestOut` | 401, 403, 404, `409 request_not_pending` |
| `GET /me/partner-profile` | partner | - | `200 {slug, display_name, bio}` | 401, 403 |
| `PATCH /me/partner-profile` | partner | `{display_name?, bio?}` | `200` profile | 401, 403, 422 |
| `GET /partners` | operator | - | `200 [{user_id, email, display_name, slug, created_at}]`, ordered by display name | 401, 403 |
| `PATCH /partners/{user_id}` | operator | `{slug}` | `200` row | 401, 403, 404, `409 slug_taken`, 422 |

- `AccessRequestOut` = `{id, name, email, phone, status, created_at, decided_at}`.
- Access-request validation:
  - `name` is trimmed, 1 to 100 characters.
  - `email` uses the existing `NormalizedEmail`.
  - `phone` is trimmed, required, matches `PHONE_RE` = `^\+?[0-9(][0-9 ()-]{5,18}[0-9]$` (a leading bracket is allowed, as in `(020) 7946-0958`), and contains at least 7 digits.
- The 202 response is identical whether a request was created or skipped (an email that already has a user, or a duplicate pending request), so the form does not reveal who has an account.
- Approve runs in one transaction. It locks the request row, calls `issue_invite` (role `investor`, inviter = the partner), then marks the request approved. If the email fails, the whole transaction rolls back and the request stays pending.
- `display_name` is trimmed, 1 to 100 characters. `bio` is at most 1,000 characters.

### Frontend routes

| Route | Access | Behaviour |
| --- | --- | --- |
| `/s/[slug]` | public | Loading, then the profile. A 404 shows "This page doesn't exist". An error shows the generic message. Signed-out visitors see the request form. Signed-in users see the profile only. |
| `/invites` | operator, partner | Existing page. Partners also get "Access requests", with a status badge per request and Approve/Dismiss for pending ones. The empty state is "No access requests yet". |
| `/profile` | partner | Display name and bio form, plus the landing URL `{origin}/s/{slug}` with a Copy button. |
| `/partners` | operator | A table of partners with an inline slug edit and Save per row. Empty state "No partners yet". |

## Testing

`docker compose exec backend pytest` is the gate. New tests cover:

- `slugify_name` and the `pick_unique_slug` suffix logic.
- `SLUG_RE` and `PHONE_RE`.
- Every branch of `resolve_attribution`.

API behaviour is checked with curl and Mailpit for each role and for anonymous callers. Pages are checked in Chrome. Report exactly what ran.

## Notes for the AI

- The 0003 backfill must not import app modules. Inline a copy of the slug logic in the migration and comment why.
- Render the bio, names, emails, and phones with interpolation only, never `v-html`. Show the bio with `whitespace-pre-line`.
- The landing page fetches `GET /landing/{slug}` with `credentials: 'include'`, so the API on :8000 can set the cookie. The cookie lives on the API host; the frontend never reads it.
- `accept_invite` already locks the invite. Load `access_request.partner_id` through the invite, and read the cookie with `Cookie(alias="ref_partner")`.
- Partner-profile creation and attribution happen in the same transaction as the user insert. If either fails, the whole accept fails.
- Form a11y as in earlier features: labels, `aria-describedby` errors, always-rendered `aria-live` regions for success and status text (so this feature does not repeat F-06/F-09), and disabled submit while in flight.
- The phone input is `type="tel"` with `autocomplete="tel"`.
- Use `navigator.clipboard.writeText` for Copy. On failure show "Copy failed, select the link instead". The link is always visible as text.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":17777,"specSha256":"c93cb8d3b5e0d759552cc27139cfc4967d4c29784278ccd04134b4cd80af39ca","branch":"refs/heads/feature/sourcer-attribution","head":"d069a7f942878d995591f5a989b5270c762cf704","baseRef":"refs/heads/main","baseCommit":"cf439814a370a68c43a5ffcb28c0dce9f3601254","sourceTree":"5be90b2747852802eed4762f2f20faa7d62d9429","landing":"local-merge","absentOptional":[]} -->

## Findings

### 3/F-10 [P1] closed - Public access-request insert fails with 500 once the statement uses a generic plan

**File:** backend/app/routers/landing.py:68
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `on_conflict_do_nothing(index_where=AccessRequest.status == AccessRequestStatus.pending)` sends the partial-index predicate as a bound parameter (`status = $n`). asyncpg caches prepared statements per pooled connection, and after about five executions Postgres switches to a generic plan. Without the literal value it can no longer infer the partial unique index `uq_access_requests_pending_partner_email`, so planning fails with `InvalidColumnReferenceError: there is no unique or exclusion constraint matching the ON CONFLICT specification`. Observed: the first few submissions returned 202, then 15 of 15 submissions with new, unique emails to `POST /landing/pat-partner/access-requests` returned 500 and wrote no rows. In steady state the public "Request an invite" form is broken for every visitor, which breaks the spec's 202 contract and the Step 3 and Step 5 done-whens. An existing user's email still returns 202 (it skips the insert), so the failure also reveals which emails have no account.
**Suggested fix:** Make the predicate a literal so it matches the index definition, for example `index_where=text("status = 'pending'")`, matching `models.py`. Confirm by sending more than 10 submissions with new emails and more than 10 duplicates through one running backend, and expect all 202 with one row per new email. No current requirement is lost.
**Resolution:** Fixed in feature 3 spec Step 7. `access_request_insert()` in `backend/app/routers/landing.py` now uses `index_where=text("status = 'pending'")`, so no status parameter is bound. `tests/test_access_request_insert.py` asserts the literal `ON CONFLICT (partner_id, email) WHERE status = 'pending' DO NOTHING` with no status parameter. Live check: 20 back-to-back submissions with fresh emails all returned 202 and created 20 rows, a repeated pending email returned 202 with no new row, and the backend log had no ON CONFLICT errors. pytest: 88 passed.
Closed 2026-11-28 by independent review of `d069a7f` (scope: current; lenses: quality, security, performance, tests). `backend/app/routers/landing.py:34-38` uses `index_where=text("status = 'pending'")`, which matches the index predicate in `models.py:235` and migration 0003. On the running backend: 25 back-to-back submissions with fresh emails all returned 202 and created 25 rows, 12 repeats of a pending email returned 202 with no new row, an existing user's email returned 202, and the backend log showed no errors. `tests/test_access_request_insert.py` passes. The repair adds no new defect.

### 3/F-11 [P3] closed - New landing and profile pages repeat the aria-live-with-v-if pattern; bio error not described

**File:** frontend/app/pages/s/[slug].vue:55
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's Notes for the AI ask for always-rendered `aria-live` regions for status text "so this feature does not repeat F-06/F-09", and for `aria-describedby` on errors. Two places miss this. The "Loading..." messages at `s/[slug].vue:55` and `frontend/app/pages/profile.vue:62` put `aria-live="polite"` on an element that `v-if` inserts together with its text. On `profile.vue:84-86`, the bio textarea's `aria-describedby` points only at `bio-hint`, and its error `<p>` has no id, so the error is not linked to the field. The success and status regions elsewhere in this feature are done correctly.
**Suggested fix:** Drop `aria-live` from the v-if loading paragraphs, or keep one always-rendered live element and change only its text. Give the bio error an id (for example `bio-error`) and add it to the textarea's `aria-describedby` when it is set. No current requirement is lost.
**Resolution:** Fixed in feature 3 spec Step 7. `aria-live` was removed from the `v-if` "Loading..." paragraphs in `s/[slug].vue` and `profile.vue`. The bio error now has `id="bio-error"`, and the textarea's `aria-describedby` is `bio-hint bio-error` while the error is shown. `npm run build` passes.
Closed 2026-11-28 by independent review of `d069a7f` (scope: current; lenses: quality, security, performance, tests). The `v-if` "Loading..." paragraphs at `s/[slug].vue:55` and `profile.vue:62` no longer carry `aria-live`. Every remaining `aria-live` region in the feature's new files (`s/[slug].vue:90`, `profile.vue:72` and `:91`, `partners.vue:53`, `AccessRequests.vue:61`) is always rendered, and only its text changes. `profile.vue:84-86` gives the bio error `id="bio-error"`, and the textarea's `aria-describedby` points to it only while the error is shown. Code inspection only. `npm run build` was not re-run in this review.

## Independent review

**Status:** passed
**Target commit:** d069a7f942878d995591f5a989b5270c762cf704
**Base commit:** cf439814a370a68c43a5ffcb28c0dce9f3601254
**Base ref:** main
**Spec hash:** c93cb8d3b5e0d759552cc27139cfc4967d4c29784278ccd04134b4cd80af39ca
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-28T02:48:52Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-28T02:51:43Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `cf439814a370a68c43a5ffcb28c0dce9f3601254..d069a7f942878d995591f5a989b5270c762cf704` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD` / `git merge-base main HEAD` / `shasum -a 256 blueprint/context/current-feature.md` / `git status --porcelain --untracked-files=all`: pass (HEAD, merge base, and spec hash match the request; only review.md and findings.md differ)
- `docker compose exec backend pytest`: pass (88 passed)
- `docker compose exec backend alembic check`: pass (no new upgrade operations; current revision 0003 head)
- 25 back-to-back `POST /landing/pat-partner/access-requests` with fresh emails, then 12 pending-email repeats and 3 existing-user submissions: pass (all 202, 25 rows, no backend errors)
- curl API checks for landing cookie rules, 404/422 paths, role guards, cross-partner 404, approve/dismiss 409, slug 409/422/404, and attribution on accept, checked with psql: pass
- `npm run build`: unavailable (not re-run by the reviewer, to avoid touching the running dev container's build output)

### Evidence

- Full delta `cf43981..d069a7f` reviewed across 22 files (backend app, migration 0003, tests, frontend pages/composables/middleware); review.md and findings.md excluded.
- F-10 repair verified live: `landing.py:34-38` literal `index_where`, 25/25 fresh submissions 202 with 25 rows, duplicates 202 with no new row.
- Attribution verified live: approved access request accepted with a different `ref_partner` cookie gave source `landing_page` to the request's partner; operator invite plus partner cookie gave `landing_page`; operator invite plus a non-partner cookie gave no row; the accept response cleared `ref_partner`.
- Landing cookie: set (HttpOnly, SameSite=Lax, Max-Age 30 days, Path=/) for anonymous callers only; not set when signed in or when a `ref_partner` cookie already exists; unknown slug 404.
- Access control: `/access-requests` 403 for operator and investor, 401 anonymous; another partner gets 404 on approve/dismiss and sees 0 rows; `/partners` 403 for partner and investor; `/me/partner-profile` 403 for operator and investor.
- F-11 repair verified by inspection of `s/[slug].vue`, `profile.vue`, `partners.vue`, and `AccessRequests.vue`.

### Findings

- F-10 [P1] closed
- F-11 [P3] closed
- No new findings. Open or unverified context entries carried unchanged: F-02 (P2 unverified), F-04 (P3), F-05 (P3), F-06 (P3), F-08 (P2), F-09 (P3), F-12 (P3), F-13 (P3 unverified)

### Remaining risk

- `npm run build` was not re-run by the reviewer; frontend compile relies on the builder's reported pass.
- No browser run in this review; UI behaviour was checked by code inspection only.
- Alembic downgrade/upgrade round trip was not re-run (downgrades are prohibited on the shared stack).
- F-13 slug race and F-12 timing gap remain open or unverified at P3; F-02 remains unverified because a fresh volume cannot be started here.
- The F-10 regression test compiles SQL only; there is no DB-backed test harness, so a future regression would be caught only by live checks.

## Try it now

Run or do:

1. In a signed-out browser window, open http://localhost:3000/s/pat-partner.
2. Fill in **Request an invite** with a name, a new email, and `07700 900123`, then submit.
3. Sign in as `partner@example.com` (request a link at `/login`, open it from Mailpit at http://localhost:8025) and open http://localhost:3000/invites.

Expected:

Step 1 shows "Pat Partner", the bio, and the request form. Step 2 shows "Thanks, Pat Partner will be in touch." Step 3 lists the request under **Access requests** with **Approve** and **Dismiss**.

This proves:

A signed-out visitor can request access through a partner's landing page, and the request reaches only that partner.
