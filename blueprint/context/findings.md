# Findings

> **Generated file.** The findings ledger: review findings raised by `/audit`
> against the work in progress, each with a durable ID, severity (P0-P3), and
> status. `/implement` marks repaired findings `fixed`, a later `/audit` pass
> moves them to `closed`, and `/complete` refuses to land while any P0 or P1
> finding is `open` or `fixed`, then archives resolved findings with the work
> and resets this file.

### F-02 [P2] unverified - Backend runs migrations before Postgres is ready on a fresh stack

**File:** docker-compose.yml:31
**Found:** 2026-11-27 by /audit independent (scope: current; lens: quality)
**Why it matters:** The backend command now runs `alembic upgrade head` as soon as the container starts. `depends_on: db` waits only for the db container to start, not for Postgres to accept connections, and no restart policy is set. On an empty `postgres_data` volume (the first `docker compose up --build` on a new clone), initdb may still be running. In that case alembic gets connection refused, `sh -c` exits, and the backend container stays down. Not reproduced: the stack could not be restarted here and the volume is already initialised.
**Suggested fix:** Add a `pg_isready` healthcheck to `db` and set `depends_on: db: condition: service_healthy` for the backend (or add `restart: on-failure`). Confirm by bringing the stack up against an empty volume.
**Resolution:** Re-examined 2026-11-27 by independent review: docker-compose.yml:29-32 is unchanged (no healthcheck, no restart policy). Still not reproduced because a fresh volume could not be started here, so it stays unverified.

### F-04 [P3] open - Invite tokens are written to the uvicorn access log

**File:** backend/app/routers/invites.py:111
**Found:** 2026-11-27 by /audit independent (scope: current; lens: security)
**Why it matters:** The spec puts the invite secret in the URL path (`GET /invites/{token}`, `POST /invites/{token}/accept`). Uvicorn's default access log records full paths, so pending invite tokens show up in plaintext in `docker compose logs backend` (observed). Anyone who can read the logs could accept a pending invite and get its role, which weakens the "only the hash is stored" design. It is P3 because the stack is local-only today and the spec requires this path shape.
**Suggested fix:** Before any logs are shared or used in production, either filter token path segments out of the access log or move the token into the request body for preview and accept. This needs a spec decision because it changes the API contract.
**Resolution:** Re-examined 2026-11-27 by independent review: still present (backend/app/routers/invites.py:110 and 118 keep the token in the path). Still open.

### F-05 [P3] open - Magic-link response time reveals whether an account exists

**File:** backend/app/routers/auth.py:65
**Found:** 2026-11-27 by /audit independent (scope: current; lens: security)
**Why it matters:** The spec says the `POST /auth/magic-link` response "does not reveal which emails have accounts." The body and status are identical, but only the existing-user branch inserts a login token and commits before responding. Measured locally over six paired requests: existing email about 3.0 ms, unknown email about 1.8 ms, consistently. With no rate limiting (out of scope), the gap could be used to enumerate members. P3 because this is an invite-only platform at low scale and the gap is small over a real network.
**Suggested fix:** Move the user lookup, token insert, and commit into the background task (it then needs its own `SessionLocal()` session), so both branches return after the same work. Alternatively, record an explicit decision to accept the timing gap. No current requirement is lost.
**Resolution:**

### F-06 [P3] fixed - Success messages use aria-live regions that are inserted with v-if

**File:** frontend/app/pages/login.vue:53
**Found:** 2026-11-27 by /audit independent (scope: current; lens: quality)
**Why it matters:** The login confirmation (`login.vue:53`) and the "Invite sent" message (`frontend/app/pages/invites.vue:103`) put `aria-live="polite"` on an element that `v-if` creates together with its text. Many screen readers announce only changes inside a live region that already existed, so these confirmations may be silent. That weakens the spec's form a11y note. Errors use `role="alert"`, which is announced more reliably, so this affects only the success messages.
**Suggested fix:** Keep the live-region element always rendered (for example, a `<p aria-live="polite">` that is empty until the message is set) and change only its text. No current requirement is lost.
**Resolution:** Fixed in feature 6 (Adopt Nuxt UI). `login.vue` and `invites.vue` now keep an always-rendered `<p aria-live="polite">` whose text alone changes; verified in Chrome (login sent message, "Invite sent to ...").

### F-09 [P3] fixed - New deal pages repeat the aria-live-inserted-with-v-if pattern

**File:** frontend/app/pages/deals/[id]/edit.vue:140
**Found:** 2026-11-28 by /audit independent (scope: current; lens: quality)
**Why it matters:** The "Saved." confirmation (`edit.vue:140`), "Uploading..." (`edit.vue:131`), and the "Loading deal..." messages (`edit.vue:93`, `pages/deals/[id]/index.vue:44`) put `aria-live="polite"` on an element that `v-if` creates together with its text, so screen readers may not announce them. This is the same pattern as F-06, but in new files from this feature. The catalogue page does it correctly, with an always-rendered live `<section>` (`pages/deals/index.vue:114`).
**Suggested fix:** Keep one always-rendered live-region element per status message and change only its text, as `deals/index.vue` does. No current requirement is lost.
**Resolution:** Fixed in feature 6 (Adopt Nuxt UI). `deals/[id]/edit.vue` keeps always-rendered live regions for uploading and saved; loading messages no longer carry `aria-live`. The rule was applied app-wide: no `aria-live` element in `frontend/app` is rendered with `v-if`/`v-else`/`v-show`. Verified in Chrome (edit Saved, upload).

### F-12 [P3] open - Access-request response time reveals whether an email has an account

**File:** backend/app/routers/landing.py:57
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec says the 202 response "does not reveal who has an account". Status and body are identical, but only the no-account branch runs the insert and commit. Measured locally over 8 requests each: existing-user email about 2.4-3.0 ms, already-pending email about 3.3-4.1 ms. This is the same class as F-05, but on a new public, unauthenticated endpoint with no rate limiting (out of scope). It is P3 for the same reasons as F-05: invite-only, low scale, and a small gap over a real network.
**Suggested fix:** Run the same work in both branches (for example, always run the guarded insert as a single `INSERT ... SELECT ... WHERE NOT EXISTS (user)` statement and commit), or record an explicit decision to accept the gap along with F-05. No current requirement is lost.
**Resolution:**

### F-13 [P3] unverified - Concurrent partner invite acceptances with the same name can 500 on the slug unique constraint

**File:** backend/app/routers/invites.py:164
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `unique_slug` reads taken slugs and then inserts without a lock or retry. Two partners with names that slugify the same, accepting at the same moment, can both pick the same slug. The second commit then raises an unhandled `IntegrityError` (500). The transaction rolls back cleanly and the user can retry, so there is no data loss. Not reproduced: it needs a timed race.
**Suggested fix:** Catch `IntegrityError` on the accept commit and retry once with a fresh `unique_slug`, or accept the risk at current scale. No current requirement is lost.
**Resolution:**

### F-17 [P3] open - reservations.created_at has no server default, unlike the spec's data contract

**File:** backend/app/models.py:259
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's `reservations` table says `created_at` is `timestamptz` with `server default now()`. The model (`models.py:259`) and migration (`backend/alembic/versions/0005_reservations.py:25`) declare it `NOT NULL` with no default. Every other `created_at` in the models uses `_created_at()`. Today `reserve` always sets `created_at` from the database's `now()`, so behavior is correct. But any other insert path (a later feature, a seed, or manual SQL) fails with a NOT NULL error instead of getting the documented default. `alembic check` reports no drift only because model and migration agree with each other.
**Suggested fix:** Use `server_default=func.now()` on the column (or `_created_at()` if it fits), and add an `0006` revision that sets `server_default now()`. Alternatively, amend the spec's table to say `created_at` is always set in Python. No current requirement is lost.
**Resolution:** Re-examined 2026-12-07 by independent review of 9bf48a2..c2283dc: still present. `Reservation.created_at` is now backend/app/models.py:275, still `mapped_column(DateTime(timezone=True))` with no server default, and migration 0008 does not change it. `reserve` still sets it from the database `now()` (backend/app/reservations.py:222), so behaviour is correct. Still open at P3.

### F-18 [P3] open - My requirements tells a no-profile partner's investor they see all deals, while visibility shows them none

**File:** backend/app/routers/partners.py:213
**Found:** 2026-12-05 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `GET /me/requirements` inner-joins `partner_profiles`. An attributed investor whose partner has no profile therefore gets 404 `no_partner`, the same as an operator-invited investor, and `pages/requirements.vue:26` then says "You were invited by the Deal Marketplace team, so you see all available deals." But `viewer_criteria` fails closed for that investor (`[NO_DEALS]`), so they actually see no deals. The spec only defines `no_partner` for investors with no attribution. P3 because every partner gets a profile when they accept their invite (`invites.py:165`), so this path is not reachable today (dev DB: 0 of 3 partners lack a profile). No authorization or data exposure is involved.
**Suggested fix:** Outer-join the profile and return 404 `no_partner` only when there is no attribution. For a missing profile, either return a distinct detail the page maps to the unexpected-error state, or accept the edge case and note it in the spec. No current requirement is lost.
**Resolution:** Re-examined 2026-12-05 by independent review of 3a875fb..337e73a: still present and unchanged. `get_my_requirements` still inner-joins `PartnerProfile` (now backend/app/routers/partners.py:210) and returns 404 `no_partner` at :217, and `pages/requirements.vue:26` still shows the "invited by the Deal Marketplace team" message, while `viewer_criteria` returns `[NO_DEALS]` (backend/app/visibility.py:52-55). Still unreachable today (dev DB: 0 of 3 partners lack a profile). Still open at P3. Re-examined 2026-12-06 by independent review of 3a875fb..86c9a7a: still present and unchanged. `get_my_requirements` inner-joins `PartnerProfile` at backend/app/routers/partners.py:211 and returns 404 `no_partner` at :218; `pages/requirements.vue:26` still shows the "invited by the Deal Marketplace team" message, while `viewer_criteria` returns `[NO_DEALS]` (backend/app/visibility.py:64-66). Still open at P3. Re-examined 2026-12-06 by independent review of 3a875fb..b124512: still present and unchanged. `get_my_requirements` inner-joins `PartnerProfile` at backend/app/routers/partners.py:211 and returns 404 `no_partner` at :218; `pages/requirements.vue:26` still shows the "invited by the Deal Marketplace team" message, while `viewer_criteria` returns `[NO_DEALS]` (backend/app/visibility.py:64-66). Still unreachable (dev DB: 0 of 3 partners lack a profile). Still open at P3. Re-examined 2026-12-07 by independent review of 84c45b2..d813a1f: still present. `get_my_requirements` is now at backend/app/routers/partners.py:225 and still inner-joins `PartnerProfile` (:233), returning 404 `no_partner` at :240. The fail-closed `[NO_DEALS]` branch is unchanged at backend/app/visibility.py:64-66. Still open at P3. Re-examined 2026-12-08 by independent review of 84c45b2..9af458c: still present and unchanged. `get_my_requirements` is at backend/app/routers/partners.py:225, inner-joins `PartnerProfile` at :233 and returns 404 `no_partner` at :240; the fail-closed `[NO_DEALS]` return is at backend/app/visibility.py:66. Still unreachable today. Still open at P3. Re-examined 2026-12-08 by independent review of 84c45b2..c77ef98: still present. `get_my_requirements` is at backend/app/routers/partners.py:229, inner-joins `PartnerProfile` at :237 and returns 404 `no_partner` at :244; the fail-closed return is unchanged at backend/app/visibility.py:66. Still open at P3.

### F-19 [P3] open - No test covers the fail-closed path for a linked investor whose partner has no profile

**File:** backend/app/visibility.py:52
**Found:** 2026-12-05 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's Notes require that "a linked investor whose partner has no profile still gets `NO_DEALS`, whatever their requirements", and this delta changed that branch to return `[NO_DEALS]` from the new list-returning `viewer_criteria`. The only related test, `test_fail_closed_scope_matches_nothing` (backend/tests/test_visibility.py:66), checks the `NO_DEALS` constant through `deal_matches`; nothing exercises `viewer_criteria` or the deal endpoints for an attributed investor whose partner has no profile, with or without a requirements row. `make_user` always creates a partner profile (backend/tests/factories.py:28-29), so the branch is never reached in tests. A regression that returned `None` there would silently widen that investor's visibility to every deal. The code is correct today (verified by reading), so this is a coverage gap, not a defect.
**Suggested fix:** Add one API test in backend/tests/api/test_visibility_api.py: attribute an investor to a partner, delete that partner's `PartnerProfile`, add a requirements row, and assert `/deals` is empty and `/deals/{id}` returns 404. No current requirement is lost.
**Resolution:** Re-examined 2026-12-06 by independent review of 3a875fb..86c9a7a: still present. The fail-closed branch is now backend/app/visibility.py:64-66; no test in backend/tests deletes a `PartnerProfile` or otherwise reaches it, and `test_fail_closed_scope_matches_nothing` (backend/tests/test_visibility.py) still only checks the `NO_DEALS` constant. Code remains correct by reading. Still open at P3. Re-examined 2026-12-06 by independent review of 3a875fb..b124512: still present. No test in backend/tests deletes a `PartnerProfile` or reaches the fail-closed branch at backend/app/visibility.py:64-66; code remains correct by reading. Still open at P3. Re-examined 2026-12-07 by independent review of 84c45b2..d813a1f: still present. This delta moves the investor branch into `investor_criteria`, but the fail-closed return remains at backend/app/visibility.py:64-66. The new `test_partner_without_profile_gets_no_profile` deletes a partner's profile but only checks the partner's recommend route (404 `no_profile`), not an investor's deal visibility. Still open at P3. Re-examined 2026-12-08 by independent review of 84c45b2..9af458c: still present. No test reaches the fail-closed return at backend/app/visibility.py:66 for an investor; code remains correct by reading. Still open at P3. Re-examined 2026-12-08 by independent review of 84c45b2..c77ef98: still present; no test reaches backend/app/visibility.py:66 for an investor. Still open at P3.

### F-24 [P3] open - Permanently unvoidable holds are retried on every deal read, and 20 of them still starve the sweep

**File:** backend/app/reservations.py:115
**Found:** 2026-12-07 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `release_deposits` selects the 20 oldest held rows by `ended_at` and leaves a row `held` after any generic `PaymentError` (for example `resource_missing` after the Stripe keys change account). Such a row is selected first again on every sweep, and the sweep runs from `expire_due` on `GET /deals`, `GET /deals/{id}` and every reservation action (backend/app/routers/deals.py:114, :129). Each poison row costs two sequential Stripe calls (cancel, then retrieve, each with a 10-second timeout) on every one of those requests. Once 20 poison rows exist, the batch is entirely poison, and newer holds are never voided by the app, which is the original F-23 starvation at a higher threshold. Stripe's 7-day auto-release is still the fallback, and the trigger is mainly a test-key account switch, so no money is lost and this is P3. Found by reading; not reproduced against Stripe.
**Suggested fix:** Stop retrying a row after a non-transient failure, for example by recording a last-attempt time and skipping rows attempted in the last hour, or by ordering by last attempt. Alternatively, accept the risk while the app stays in test mode. No current requirement is lost.
**Resolution:**

### F-25 [P3] open - Downgrading 0008 leaves deals with a pending reservation stuck in reserved

**File:** backend/alembic/versions/0008_stripe_deposit.py:46
**Found:** 2026-12-07 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The downgrade rewrites `pending` and `abandoned` reservations to `expired`, but it does not touch `deals`. A deal held by a pending reservation keeps `status = 'reserved'` with no active reservation. Lazy expiry only frees deals for rows it updates, `release` and `sell` need an active reservation, and delete needs `available`, so the deal cannot be reserved or managed in the app again without manual SQL. Rewriting `abandoned` rows to `expired` also starts a 24-hour cooldown that the investor did not have before. This follows the spec's downgrade wording, affects only a rollback with pending rows present, and the round trip on an empty `deal_test` passes, so it is P3.
**Suggested fix:** Before rewriting the rows, set `deals.status = 'available'` for deals whose reservation is `pending` (and `reserved`), and map `abandoned` to a status without a cooldown, or accept it as a known limitation of rolling back. No current requirement is lost.
**Resolution:**

### F-26 [P3] open - Funnel test cannot tell "joined" windowed by accepted_at from windowing by the request's created_at

**File:** backend/tests/api/test_invite_tools_api.py:146
**Found:** 2026-12-07 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec says joined investors are "windowed by `accepted_at`" (backend/app/invite_tools.py:79 does this correctly). But in `test_activity_funnel`, every joined row has its request `created_at`, its invite `created_at` and its `accepted_at` on the same side of the 30-day boundary. The qr row is all `now()`. The share row is a request from 40 days ago, with an invite created 40 days ago and accepted 39 days ago. A regression that windowed joined by `AccessRequest.created_at` or `Invite.created_at` would therefore still pass. Code is correct by reading, so this is a coverage gap, not a defect.
**Suggested fix:** Add one joined row whose request is older than 30 days but whose invite was accepted within the window (for example, request `now() - 40 days`, `accepted_at = now() - 1 day`), and assert it counts in `last_30_days`. No current requirement is lost.
**Resolution:**

### F-27 [P3] open - Attributed-deals test omits the pending reservation status the spec lists

**File:** backend/tests/api/test_dashboard_api.py:138
**Found:** 2026-12-09 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's Step 1 Done-when says the tests show only completed reservations count as attributed deals, "not pending, active, released, cancelled, expired or abandoned". `test_only_completed_sales_are_attributed` creates released, cancelled, expired, abandoned and active rows, but no `pending` one. The query filters on `status == completed` (backend/app/routers/partners.py:480), so the code is correct by reading. But a regression that widened the filter to the deal-holding statuses (`pending`, `active`) or to "not released/cancelled/expired" would only be partly caught. This is a coverage gap against the spec's checklist, not a defect.
**Suggested fix:** Add a third linked investor with a `pending` reservation on another deal (one pending-or-active per investor) and keep the `total == 2` assertion. No current requirement is lost.
**Resolution:**

### F-31 [P3] open - No test covers a yield-less deal through the deal API or the min-yield filter

**File:** backend/tests/api/test_agent_api.py:100
**Found:** 2026-12-09 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's In scope says the min-yield filter excludes deals with no yield, and that the list and detail show such deals with "Yield not provided". `test_yield_is_optional` checks only the stored row. No test sends a null-yield deal through `GET /deals` or `GET /deals/{id}` (where `DealOut.yield_pct` became `Decimal | None`), or through `min_yield`. The code is correct: a throwaway probe in the container's `/tmp` showed the list and detail return `yield_pct: null`, and `min_yield=0` returns 0 deals because SQL `>=` drops NULL (backend/app/deals.py:32). But a regression that coalesced null yields into the filter, or made `yield_pct` required on output again, would pass the suite. This is a coverage gap, not a defect.
**Suggested fix:** Extend `test_yield_is_optional` (or add one test): as the operator, assert the deal appears in `GET /deals` with `yield_pct` null, and that `GET /deals?min_yield=0` leaves it out. No current requirement is lost.
**Resolution:**

### F-32 [P3] open - No test sends an unknown agent pd_subtype or an explicit null subtype on a PD deal patch

**File:** backend/tests/api/test_pd_subtypes_api.py:113
**Found:** 2026-12-20 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's Data / contracts section says an unknown agent `pd_subtype` is a 422. `test_agent_push_with_and_without_subtype` and the `AgentDealIn` unit tests (backend/tests/test_pd_subtypes.py:61) only send known values, display names and a subtype without PD. The operator-side patch tests cover a title-only save of a subtype-less PD deal, but not `PATCH {"pd_subtype": null}` on a PD deal that already has a subtype. The code handles both correctly by reading: the `Literal[PD_SUBTYPES]` type rejects unknown values after `_slug` (backend/app/schemas.py:631), and `update_deal` re-checks the merged deal with `required=True` (backend/app/routers/deals.py:173). But a regression that loosened the agent field to `str`, or skipped the merged check when `pd_subtype` is sent, would pass the suite. This is a coverage gap, not a defect.
**Suggested fix:** Add `pd_subtype="castles"` to the agent test (expect a 422 on `pd_subtype` and no deal created), and a patch of `{"pd_subtype": null}` on a subtyped PD deal (expect a 422 on `pd_subtype` and the stored subtype unchanged). No current requirement is lost.
**Resolution:**

### F-33 [P3] open - Comps scroll container is named with aria-labelledby on a role-less div

**File:** frontend/app/components/DealScenario.vue:49
**Found:** 2027-01-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The horizontally scrollable comps wrapper is a plain `<div>` with `tabindex="0"` and `aria-labelledby`. A `div` has the generic role, and ARIA 1.2 does not allow naming on generic elements, so axe reports it (`aria-prohibited-attr`). Screen readers may also drop the name, so keyboard users who tab to the scroll stop hear no label for it. The spec asks the section to keep the page's accessible heading pattern. P3 because the `<table>` still has its visually hidden caption and the section is labelled by its `h4`, so the content stays reachable and named.
**Suggested fix:** Add `role="region"` to the wrapper so the existing `aria-labelledby` is valid. No current requirement is lost.
**Resolution:** Re-examined 2027-01-02 by independent review of 46fd26e..bc849ec: still present, the wrapper is now frontend/app/components/DealScenario.vue:62 with `tabindex="0"` and `aria-labelledby` but no role. Still open at P3.

### F-35 [P3] open - PNG and WebP photos are embedded at full resolution on every PDF request

**File:** backend/app/analysis_pdf.py:99
**Found:** 2027-01-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `_photo` scales only the drawn size (at most the page width by 8 cm). ReportLab still decodes a PNG or WebP photo and re-encodes its full pixel data into every PDF, and the spec builds one per request with no cache. A database-free probe showed a 12 MP photographic PNG (36 MB, above the 10 MB upload cap but the same scaling) took 5.2 s and gave a 45 MB PDF. The whole PDF is held in memory before it is sent. A 400 MP decompression-bomb PNG was safely skipped, because Pillow raises and the photo is logged and dropped. JPEG passes through without re-encoding, and uploads are capped at 10 MB, so the real cost is a few seconds and tens of MB per download of a deal with a large PNG or WebP first photo. That makes it P3.
**Suggested fix:** Downscale the photo with Pillow to the needed print size (for example, at most about 1600 px on the long edge) and save it as JPEG before handing it to `Image`. Or accept it at current scale. No current requirement is lost.
**Resolution:** Re-examined 2027-01-02 by independent review of 46fd26e..bc849ec: still present, `_photo` (backend/app/analysis_pdf.py:115-128) still passes the original bytes to `Image` and only scales the drawn size. Still open at P3.

### F-36 [P3] open - Newline-heavy prose at the limits takes about 13 s of CPU per PDF download

**File:** backend/app/analysis_pdf.py:92
**Found:** 2027-01-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `_text` turns every `\n` into `<br/>`, and the spec relies on the field limits to bound the per-request work. A database-free probe of `build_analysis_pdf` with 10 scenarios whose name, summary, narrative, exit logic and methodology, plus the notes, are all `"x\n"` repeated to their limits (about 85,000 rendered lines) took 12.8 s and produced a 0.9 MB PDF of well over 1,000 pages. A fully maxed analysis with normal wrapped text took 2.5 s. The PDF is rebuilt on every request with no cache, in Starlette's shared threadpool (40 threads by default), so a handful of concurrent downloads of such a deal would delay other threadpool work such as photo reads. It needs pathological input from the API-key agent and a signed-in viewer, and nothing fails or leaks, so it is P3.
**Suggested fix:** Accept it at current scale (the agent is trusted and prose is plain text), or cap the rendered line breaks per field (for example, collapse three or more consecutive newlines to two and limit each field to a few hundred lines) in the schema or in `_text`. No current requirement is lost if the cap sits well above real prose.
**Resolution:**
