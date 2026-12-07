# Feature: Partner invite tools

**From build-plan:** feature 9
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/partner-invite-tools`

## Goal

Partners get invite tools on their Invites page:

- a personal invite link they can copy
- a QR code to view and download, for networking events
- a one-tap share button that opens the device's share sheet
- basic invite activity: how many people arrived, asked for access and joined through each channel

Decisions already made (user, 2026-12-07):

- **Link target:** the existing partner landing page `/s/{slug}`, tagged by channel with `?via=link`, `?via=qr` or `?via=share`. There is no new invite code or short link. Visitors get the same first-touch referral cookie and access-request form as today.
- **Activity:** a funnel by channel. Landing-page visits, access requests and joined investors are counted for the last 30 days and all time, split into link / QR / share / direct.
- **QR code:** generated on the backend with the Python package `segno`, served as SVG for viewing and PNG for download.

## In scope

- **New dependency:** `segno`, pinned in `backend/requirements.txt`.
- **New `invite_channel` enum:** `link`, `qr`, `share` and `direct`.
  - **New table `landing_visits`:** `id` uuid primary key; `partner_id`, a foreign key to `users` with `ON DELETE CASCADE`; `channel` (`invite_channel`); `created_at` timestamptz defaulting to `now()`. It has an index on `(partner_id, created_at)`. It stores no IP address, user agent or other personal data.
  - **New column `access_requests.channel`:** `invite_channel`, nullable. Requests made before this feature stay null and count as `direct`.
- **`GET /landing/{slug}`:**
  - Takes an optional `via` query parameter. `link`, `qr` and `share` keep their channel; a missing or unknown value becomes `direct`, never a 422.
  - It records one visit only when it already sets the first-touch cookie today: the visitor is anonymous and has no `ref_partner` cookie. So each browser counts once, for the first partner it reached, and refreshes, signed-in members and visitors who came from another partner add nothing.
  - The response is unchanged.
- **`POST /landing/{slug}/access-requests`:** takes an optional `channel` field (`link` | `qr` | `share` | `direct`) and stores it. It defaults to `direct`, and any other value returns 422.
  - The response stays identical whether or not a row is created (unchanged contract).
- **Landing page:** reads `route.query.via`, passes it to the landing GET, and sends the matching `channel` with an access request.
- **Partner-only API endpoints:**
  - `GET /me/invite-link` returns `{ "url": "<FRONTEND_BASE_URL>/s/<slug>" }`.
  - `GET /me/invite-qr.svg` and `GET /me/invite-qr.png` serve the QR image for `<base>/s/<slug>?via=qr`. The PNG is sent as an attachment named `invite-qr-<slug>.png`.
  - `GET /me/invite-activity` returns the funnel (see Data / contracts).
- **InviteTools component on `/invites` for partners**, above the existing email invite form:
  - The invite link (`?via=link`) with a "Copy link" button.
  - The QR code image with a "Download QR code" link.
  - A "Share" button. It uses the Web Share API with the `?via=share` link; where the browser has no Web Share API, it copies that link instead and says so.
  - The activity table.
  - Loading, error and success states, with an always-rendered `aria-live` status.
- **Overview and plan wording:** the overview data model is updated to match (`landing_visits` and `access_requests.channel` in place of the invite-link and QR kinds of `InviteActivity`), with the source hash unchanged unless the plans change. No plan edit is needed: the build-plan line already describes this feature.

## Out of scope

- A separate invite code, short link, or link regeneration.
- Recommending or sending deals, and their activity kinds (feature 10).
- The partner dashboard (feature 12). It can reuse InviteTools later.
- Tracking copies, shares or downloads as events. The funnel measures what visitors do, not partner clicks.
- Operator views of partners' activity, and exports or charts.
- Bot filtering, rate limiting or IP-based deduplication. The cookie-based first-visit rule is the only deduplication (invite-only, low scale).
- Changes to attribution rules (first touch wins, the 30-day cookie).

## Build loop

- `workflow.stepReview: feature`: build all steps, then present one final review packet.
- `workflow.checkpointCommits: disabled`: no per-step checkpoint commits. `/complete` makes the single feature commit.
- Independent review is selected (`when-sensitive`): this feature adds a migration and an unauthenticated write path (visit recording on the public landing GET). Its checkpoint commit needs explicit approval when `/implement` reaches it.

## Build steps

- [x] **Step 1 - Data and tracking.**
  - **Migration `0009_invite_tools`:** creates the `invite_channel` enum, the `landing_visits` table with its index, and the nullable `access_requests.channel` column. The downgrade drops all three.
  - **Models:** `InviteChannel` and `LandingVisit`, plus `AccessRequest.channel`.
  - **Schemas:** `AccessRequestIn` gains `channel: InviteChannel = InviteChannel.direct`, and `extra="forbid"` stays.
  - **`landing` router:**
    - Parses `via` with a helper, `channel_from_via(value: str | None) -> InviteChannel`, where unknown values become `direct`.
    - Adds a `LandingVisit` row and commits only in the branch that sets the cookie.
    - `request_access` stores `payload.channel`.
  - **Done when:** focused tests pass for:
    - An anonymous first visit with `via=qr` records one `qr` visit.
    - A missing or unknown `via` records `direct`.
    - A second visit carrying the cookie, a signed-in visit, and an unknown slug (404) record nothing.
    - An access request stores its channel. A bad channel gives 422, and leaving it out gives `direct`.
    - `alembic upgrade`, `downgrade 0008` and `upgrade head` all succeed on `deal_test`, and `alembic check` is clean.

- [x] **Step 2 - Partner invite API and QR.**
  - **Dependency:** pin the current `segno` release, then rebuild the backend image.
  - **New `backend/app/invite_tools.py`:**
    - `invite_url(slug, channel)` builds `<FRONTEND_BASE_URL>/s/<slug>` plus `?via=<channel>` for any channel except `direct`.
    - `qr_svg(url) -> bytes` and `qr_png(url) -> bytes` use segno with error level `m`, border 4, and scales chosen so the PNG is at least 600 px wide.
    - `invite_activity(db, partner_id, now)` returns the funnel.
  - **Routes in `backend/app/routers/partners.py`,** all `partner_only` and scoped to the caller's own profile. A partner without a profile gets 404 `no_profile`, which is unreachable today.
    - `GET /me/invite-link`
    - `GET /me/invite-qr.svg` (`image/svg+xml`, `Cache-Control: private, max-age=300`)
    - `GET /me/invite-qr.png` (`image/png`, `Content-Disposition: attachment; filename="invite-qr-<slug>.png"`)
    - `GET /me/invite-activity`
  - **Funnel counts:**
    - **visits:** `landing_visits` rows for this partner.
    - **requests:** `access_requests` rows for this partner, with `channel` null counted as `direct`.
    - **joined:** invites with `accepted_at` set whose `access_request_id` points to this partner's access request, grouped by that request's channel and windowed by `accepted_at`.
    - The 30-day window is `created_at` (or `accepted_at`) ≥ `now - 30 days`.
    - All four channels are always returned, in the order link, qr, share, direct, with zeros where there is no data.
  - **Done when:** tests pass for:
    - The URL and channel formatting.
    - The SVG starting with `<?xml` or `<svg` and containing `<path`.
    - The PNG magic bytes and attachment header.
    - The QR output equalling `segno.make(expected_url, error='m')` rendered with the same options, which proves the encoded URL.
    - Funnel counts across channels and the 30-day boundary, with a null channel counted as `direct` and joined grouped by request channel.
    - Investor, operator and anonymous callers getting 403 or 401.
    - Each partner seeing only their own counts.

- [x] **Step 3 - InviteTools UI.**
  - **`usePartners.ts`:** `inviteLink()`, `inviteActivity()`, and `inviteQrSrc` / `inviteQrDownload` URLs built from `apiBase`, as `photoSrc` already does.
  - **New `frontend/app/components/InviteTools.vue`,** rendered on `pages/invites.vue` only when `isPartner`, above the email invite form, in a card headed "Your invite link":
    - **Link:** a read-only input labelled "Invite link" showing the `?via=link` URL, with a "Copy link" button. Copying uses `navigator.clipboard.writeText`. Success shows "Link copied."; failure shows "Couldn't copy. Select the link and copy it."
    - **QR code:** an `<img>` with alt "QR code for your invite link", about 192 px square, on a white background in both colour modes so it scans. A "Download QR code" link points to the PNG endpoint.
    - **Share:** a "Share" button. If `navigator.share` exists, it calls it with title "Deal Marketplace", text "Join me on Deal Marketplace" and the `?via=share` URL; cancelling (`AbortError`) is silent. Otherwise it copies the share URL and shows "Share link copied."
    - **Activity:** a table captioned "Invite activity" with rows Link, QR code, Share and Direct / other, and columns Visits, Requests and Joined, each showing "last 30 days / all time". Loading shows "Loading activity...". An error shows the unexpected-error message. All zeros adds the note "No activity yet. Share your link to get started."
    - The status messages use one always-rendered `aria-live="polite"` paragraph.
  - **Landing page `pages/s/[slug].vue`:** passes `via` to `landing(slug, via)` and sends `channel` with `requestAccess`. `channel` is `via` if it is one of `link`, `qr` or `share`, otherwise `direct`.
  - **Done when:**
    - `npm run build` passes.
    - **Chrome, as Pat Partner:** `/invites` shows the link, QR, Share and the activity table. Copy link shows "Link copied.", Download fetches `invite-qr-<slug>.png`, and Share falls back to copying on desktop Chrome where Web Share isn't available.
    - **Chrome, landing:** opening `/s/<slug>?via=qr` in a fresh anonymous context, then submitting an access request, raises the QR visits and requests counts by 1 on `/invites`.
    - **Layout:** no horizontal scroll at 390px; light and dark contrast are clean; the QR stays dark on white in dark mode; no console errors.
    - Dev data changed by the check is restored afterwards: the visits and requests created are deleted.

- [x] **Step 4 - Overview data model.**
  - Update the `InviteActivity / Recommendation` passage in `blueprint/context/project-overview.md`. Invite link and QR activity now live in `landing_visits` (`partner_id`, `channel`, `created_at`) and `access_requests.channel`; `InviteActivity` keeps only the recommend and send kinds, for feature 10.
  - Note that the personal invite link is `/s/{slug}?via=<channel>`, and drop `PartnerProfile.invite_code` from the model.
  - Recompute the source hash only if the plans changed. They shouldn't.
  - **Done when:** the overview reads correctly and its hash still matches `ohash`.

## Files / areas

- **Backend:**
  - `backend/requirements.txt`, `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/invite_tools.py` (new)
  - `backend/app/routers/landing.py`, `backend/app/routers/partners.py`
  - `backend/alembic/versions/0009_invite_tools.py`
- **Backend tests:** `backend/tests/test_invite_tools.py` (new), `backend/tests/api/test_invite_tools_api.py` (new), `backend/tests/api/test_access_requests_api.py`
- **Frontend:** `frontend/app/components/InviteTools.vue` (new), `frontend/app/pages/invites.vue`, `frontend/app/pages/s/[slug].vue`, `frontend/app/composables/usePartners.ts`
- **Docs:** `blueprint/context/project-overview.md`

## Data / contracts

- **`invite_channel` enum:** `link | qr | share | direct`.
- **`landing_visits`:** `(id uuid pk, partner_id uuid fk users on delete cascade, channel invite_channel not null, created_at timestamptz not null default now())`, indexed on `(partner_id, created_at)`.
- **`access_requests.channel`:** `invite_channel`, nullable. Null means a pre-feature row and is reported as `direct`.
- **`GET /landing/{slug}?via=`:** the response shape is unchanged. A visit is recorded only when the first-touch cookie is set in this response.
- **`POST /landing/{slug}/access-requests`:** the body is `{name, email, phone, channel?}`. `channel` is optional and defaults to `direct`; any other value returns 422. The 202 response is unchanged.
- **`GET /me/invite-link`** (partner): `{"url": "http://localhost:3000/s/pat-partner"}`. The client appends `?via=`.
- **`GET /me/invite-qr.svg` and `/me/invite-qr.png`** (partner): encode `<url>?via=qr`.
- **`GET /me/invite-activity`** (partner):
  ```json
  {
    "channels": [
      { "channel": "link",
        "visits": {"last_30_days": 0, "all_time": 0},
        "requests": {"last_30_days": 0, "all_time": 0},
        "joined": {"last_30_days": 0, "all_time": 0} }
    ]
  }
  ```
  - `channels` always has four entries, in the order link, qr, share, direct.
- **Errors:** 401 when not signed in; 403 for any role other than partner; 404 `no_profile`; 404 `partner_not_found` for an unknown slug (unchanged).
- **Safe rendering:** the URL is shown with text interpolation and in the input's `value`, never as `v-html`.

## Testing

- **Backend:** `docker compose exec backend pytest`, run once after all steps. Focused files while iterating.
- **QR content:** proven by comparing bytes to `segno` output for the expected URL. Rendering is deterministic for the same input and options.
- **Migration:** round trip on `deal_test` only.
- **Frontend:** `npm run build`. Chrome checks as listed in Step 3. Web Share itself can't be exercised on desktop Chrome; the fallback can.

## Notes for the AI

- Keep visit recording inside the existing first-touch branch of `landing()`, so its deduplication rule and the cookie rule can't drift apart.
- `channel_from_via` must never raise. A public link with a mistyped `via` should still load.
- The QR image is cross-origin (from `:8000`); the session cookie is sent the same way it is for deal photos. Check it renders, and check the download is named correctly through `Content-Disposition`, since the `download` attribute is ignored cross-origin.
- Restore dev data after the browser checks.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":14463,"specSha256":"70375b14d06b975b4029dd400b64b738d159367d902bb9600cc7873c5acac014","branch":"refs/heads/feature/partner-invite-tools","head":"a7b43cc3f4aabb6d042957cb83d4eed6067e3819","baseRef":"refs/heads/main","baseCommit":"75107bf7a98ec80b6c93d2605a8d013c8fcdbd29","sourceTree":"3b1bdc41f96ab7fb78e8f7354fc67239e1341467","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** a7b43cc3f4aabb6d042957cb83d4eed6067e3819
**Base commit:** 75107bf7a98ec80b6c93d2605a8d013c8fcdbd29
**Base ref:** main
**Spec hash:** 70375b14d06b975b4029dd400b64b738d159367d902bb9600cc7873c5acac014
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-07T15:01:18Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-07T15:02:54Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `75107bf7a98ec80b6c93d2605a8d013c8fcdbd29..a7b43cc3f4aabb6d042957cb83d4eed6067e3819` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD and merge base match, spec hash matches, only review.md dirty)
- `docker compose exec -T backend pytest -q`: pass (273 passed)
- `docker compose exec -T backend alembic check`: pass (no new upgrade operations detected)
- `alembic downgrade 0008 && alembic upgrade head` against `deal_test` (inside the backend container): pass (ends at 0009 head)
- `docker compose exec -T frontend npm run build`: pass (client, server and Nitro built; only pre-existing cssnano/devSourcemap warnings)

### Evidence

- Reviewed all 15 changed files in the delta, plus callers: backend/app/routers/landing.py (visit insert stays inside the existing first-touch cookie branch, lines 69-80), backend/app/db.py (`expire_on_commit=False`, so `profile` is safe to return after the new commit), backend/app/routers/invites.py (how `access_request_id` links invites to requests), and frontend/app/pages/invites.vue (`isPartner` gate).
- Security: all four `/me/invite-*` routes use `partner_only` and resolve the caller's own profile by `partner.id`, so there is no client-controlled ownership. The `Content-Disposition` filename uses a slug constrained by `is_valid_slug`. The SVG is generated by segno from a server-built URL. `via` is never stored raw and never raises. `landing_visits` stores no personal data. The URL is rendered through interpolation and `:model-value`, not `v-html`.
- Performance: the funnel is three grouped queries per request, and `landing_visits` has the `(partner_id, created_at)` index. Unbounded visit inserts from cookie-less bots are explicitly out of scope in the spec (no rate limiting or bot filtering).
- Tests: the API tests cover first visit, cookie/signed-in/404/other-partner non-recording, unknown or overlong `via`, channel storage with 422 and the default, auth 401/403 per route, `no_profile`, per-partner isolation, and the funnel. The unit tests compare QR bytes to segno output. No skipped or focused tests were found in the new files.
- Overview data model updated as Step 4 describes (LandingVisit added, `invite_code` removed, InviteActivity narrowed to recommend/send).

### Findings

- F-26 [P3] open: the funnel test does not discriminate joined windowing by `accepted_at` (new; non-blocking)
- Existing ledger entries were context only. None are in files this delta changed in a way that affects their status.

### Remaining risk

- Chrome/browser evidence (Step 3 Done-when: copy, download filename, Share fallback, 390px layout, dark-mode QR, cross-origin QR cookie) was not re-run by this reviewer. Check was not required.
- Web Share itself cannot be exercised on desktop Chrome; only the copy fallback can.
- No lint, format or typecheck command is configured for either app, and there is no frontend unit test runner.
- Anyone without the cookie can inflate visit counts and grow `landing_visits` without bound. The spec accepts this as out of scope at invite-only, low scale.

## Try it now

Run or do:

1. Sign in as `partner@example.com` and open http://localhost:3000/invites.
2. Click Copy link, then Download QR code.
3. In a private window, open http://localhost:3000/s/pat-partner?via=qr and submit an access request.
4. Reload /invites as the partner.

Expected:

The "Your invite link" card shows the link, a QR code on white, a Share button and the activity table. Copy link shows "Link copied." and the download saves `invite-qr-pat-partner.png`. After step 3, the QR code row's Visits and Requests both rise by 1. Afterwards, delete the test rows: `DELETE FROM landing_visits;` and the test access request.

This proves:

Partners get a personal link and QR code, and visits and access requests from each channel are counted in their invite funnel.
