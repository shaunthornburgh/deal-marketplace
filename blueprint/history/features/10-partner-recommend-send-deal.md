# Feature: Partner recommend / send deal

**From build-plan:** feature 10
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/partner-recommend-send-deal`

## Goal

Partners can recommend a deal to one of their linked investors, who then sees it in a "Recommended for you" section on `/deals` and as a "Recommended by <partner>" badge on the deal page. Partners can also email a deal to someone who isn't a user yet. The email is an investor invite that names the deal. Accepting it links the new investor to the partner with attribution source `recommend_send` and opens that deal. Both actions take an optional note.

## In scope

- **Recommend (partner -> linked investor):**
  - Allowed only for a deal the partner can see that isn't `sold`, and only for an investor linked to that partner who can also see the deal under their requirements.
  - Each investor gets one recommendation per deal.
  - The investor is also emailed. The email names the deal, includes the note and links to the deal page. The in-app section and badge stay.
- **Send (partner -> non-user email):**
  - Creates a normal investor invite through the existing `issue_invite` path, so the existing rules apply: 7-day expiry, one pending invite per email, and 409 for existing users.
  - The invite carries the deal and the note.
  - The email names the deal by title only and includes the note.
- **Accepting a deal invite:**
  - Attribution source is `recommend_send` when the inviter is a partner and the invite has a deal.
  - The send record gets the new investor's id, so the deal shows in their Recommended section.
  - The invite page names the deal and opens `/deals/<id>` after accepting.
- **Partner UI:** a "Recommend this deal" card on the deal page for partners.
- **Investor UI:**
  - A "Recommended for you" section on `/deals`, with a "Recommended by <partner>" badge on each card.
  - A "Recommended by <partner>" badge and the note on the deal page.
- **Overview:** update the data model.

## Out of scope

- Other email notifications from post-MVP feature 16 (reservation expiry, new matching deals). The recommend email is pulled forward into this feature at the user's request (2026-12-08).
- Showing deal data to non-users, other than the title in the email and on the invite page.
- A history of sent deals beyond what `/invites` already lists, and send counts in the invite funnel (the sourcer dashboard is feature 12).
- Editing or withdrawing a recommendation.
- Operator recommend or share (feature 11).
- Changes to fee recording.

## Build loop

- `workflow.stepReview` is `feature`: build every step, then present one final review packet.
- `workflow.checkpointCommits` is `disabled`: there are no per-step commits. `/complete` creates the single feature commit.

## Build steps

- [x] **Step 1 - Data model and migration.**
  - **Enum and table:**
    - New `recommendation_kind` enum: `recommend`, `send`.
    - New `deal_recommendations` table (columns in Data / contracts).
    - Add `deal_id` to `invites`: nullable FK `deals.id` with `ON DELETE SET NULL`.
    - New migration `0010_deal_recommendations.py` with a downgrade that drops all of the above.
  - **Models:** `RecommendationKind`, `DealRecommendation`, `Invite.deal_id`.
  - **Done when:**
    - `alembic downgrade 0009`, then `alembic upgrade head`, succeeds on `deal_test`.
    - `alembic check` reports no new operations.
    - The full backend suite still passes.

- [x] **Step 2 - Recommend API and investor visibility.**
  - **`GET /me/deals/{deal_id}/recommendations`** (partner only): `{investors: [{id, name, email, eligible, recommended_at}]}`.
    - Lists all of the partner's linked investors, sorted by name.
    - `eligible` means the investor can see the deal under their own `viewer_criteria`.
    - `recommended_at` is when this deal was recommended to them, or null.
  - **`POST /me/deals/{deal_id}/recommendations`** (partner only), body `{investor_id, note}`. Returns 201 with `{investor_id, note, created_at}`.
  - **Investor side:** `DealOut` gets `recommendation: {partner_name, note, created_at} | null`.
    - It is filled only when the viewer is an investor with a recommendation row for that deal.
    - For list views it is loaded in one query per request.
  - **Done when** API tests cover:
    - The happy path and its stored row.
    - The note limit (422 over 500 characters, after trimming).
    - Every error code from Data / contracts that applies to recommend.
    - A rival partner getting 404 `investor_not_found` for an investor who isn't theirs.
    - A duplicate getting 409 `already_recommended`. A race is caught through the unique index (`IntegrityError` mapped to 409).
    - Partner-only access: 401 signed out, 403 for other roles.
    - `recommendation` appearing only for the target investor in `GET /deals` and `GET /deals/{id}`, and never for other investors, partners or the operator.

- [x] **Step 3 - Send API and invite acceptance.**
  - **`POST /me/deals/{deal_id}/sends`** (partner only), body `{email, note}`. Returns 201 `{email, expires_at}`.
    - Same deal checks as Recommend (visible to the partner, not sold).
    - Calls `issue_invite` with the deal and note. A rejection keeps the existing `user_exists`, `invite_pending` and `email_failed` (502) behaviour.
    - The email text is in Data / contracts.
    - Creates a `send` recommendation row with `recipient_email` and `invite_id` in the same transaction as the invite.
  - **`GET /invites/{token}`** adds `deal: {id, title} | null`.
  - **`POST /invites/{token}/accept`**:
    - Attribution uses `recommend_send` when the invite has a deal and the inviter is a partner. Otherwise the existing `resolve_attribution` order applies.
    - It sets `investor_id` on the invite's send row.
  - **Done when** tests cover:
    - The send happy path: the faked `send_email` receives the title and note, the invite has `deal_id`, and the send row exists.
    - Each error case, including the email failure leaving no invite and no row.
    - `resolve_attribution` unit cases for `recommend_send`.
    - After acceptance, the attribution source is `recommend_send`, and the deal shows as recommended for the new investor in `GET /deals/{id}`.
    - The preview includes the deal, and has `deal: null` for normal invites.
    - The full suite passes.

- [x] **Step 4 - Partner UI: "Recommend this deal" card.**
  - **Where:** new `frontend/app/components/RecommendPanel.vue`, rendered on `pages/deals/[id]/index.vue` for partners when the deal isn't sold.
  - **Note:** a shared "Note (optional)" textarea with a 500-character counter.
  - **"Your investors" list:**
    - Each row shows name and email.
    - Then either a "Recommend" button, "Recommended <date>", or the disabled text "Can't see this deal (their requirements)".
    - Empty state: "You have no linked investors yet."
  - **"Send to someone new" form:**
    - A labelled "Email" input and a "Send invite with this deal" button.
    - Client-side email validation, with the error associated to the field and cleared on edit.
  - **States:**
    - Loading: "Loading investors...".
    - Error: the unexpected-error message.
    - One always-rendered `aria-live="polite"` status, using the messages in Data / contracts.
    - On success the note and email are cleared, and the list reloads.
  - **Done when:**
    - `npm run build` passes.
    - In Chrome as Pat Partner, recommending to a linked investor turns the row into "Recommended <date>".
    - Sending to a new email shows "Invite sent to <email>." and the mail appears in Mailpit with the deal title and the note.
    - No horizontal scroll at 390px, clean light and dark contrast, and no console errors.

- [x] **Step 5 - Investor UI and invite page.**
  - **`pages/deals/index.vue`:** when any listed deal has `recommendation`, a section headed "Recommended for you" appears above the main grid.
    - It shows those deals as the existing cards, each with a "Recommended by <partner_name>" badge.
    - They also stay in the main list.
    - Nothing extra shows when there are none.
  - **`pages/deals/[id]/index.vue`:** the badge, plus the note in a quote block with plain text and `whitespace-pre-line`, never `v-html`.
  - **`pages/invite/[token].vue`:** when the preview has a deal, show "<inviter> has shared a deal with you: <title>", and after accepting navigate to `/deals/<id>` instead of `/`.
  - **Done when:**
    - `npm run build` passes.
    - Chrome as the recommended investor shows the section and the badge with the note.
    - Accepting a sent invite in a fresh browser context opens the deal page with the badge.
    - Layout and contrast checks as in Step 4.
    - Dev data changed by the checks is restored afterwards: the recommendations, invite, user and attribution created are deleted.

- [x] **Step 6 - Overview data model.**
  - Update `InviteActivity / Recommendation` in `blueprint/context/project-overview.md` to the `deal_recommendations` table and `invites.deal_id`.
  - Remove the open question "Feature 10 sends email, but no email provider is in the stack", because SMTP via `app/email.py` exists. Don't change the plans.
  - **Done when:** the overview reads correctly and its hash still matches `ohash`.

- [x] **Step 7 - Repair F-27: one `_own_profile`.**
  - Keep a single `_own_profile` in `backend/app/routers/partners.py`, defined before its first caller, raising 404 `no_profile`. Remove the duplicate.
  - **Done when:** `grep -c "def _own_profile"` gives 1, the `no_profile` tests in `test_invite_tools_api.py` and `test_recommendations_api.py` pass, and the full backend suite passes.

- [x] **Step 8 - Email the investor on Recommend.**
  - `POST /me/deals/{deal_id}/recommendations` emails the investor as in Data / contracts, after the row is flushed and before commit. Reuse one helper for the "thinks you'll be interested" line and quoted note shared with the send email.
  - `RecommendPanel.vue` shows "Recommended to <name> and emailed them."; `email_failed` already maps to its message.
  - **Done when:**
    - API tests: the recommend email goes to the investor with the subject, title, quoted note and `/deals/<id>` link; no note means no quote; a duplicate sends no second email; an email failure returns 502 `email_failed` and leaves no row, and a retry then succeeds. The full backend suite passes and `npm run build` passes.
    - Chrome: recommending shows the new success message, and Mailpit holds the email with the deal link. The test data is deleted afterwards.

- [x] **Step 9 - Repair F-28: overview wording for the recommend email.**
  - In `blueprint/context/project-overview.md`, say investors get an email on Recommend as well as the in-app section and badge, and note on feature 16 that this email shipped early in feature 10. Don't change the plans.
  - **Done when:** the overview no longer says "in-app only", its source hash still matches `ohash`, and the full backend suite passes.

## Files / areas

- **Backend:**
  - `backend/app/models.py`, `backend/app/schemas.py`, `backend/alembic/versions/0010_deal_recommendations.py` (new)
  - `backend/app/recommendations.py` (new: eligibility, note normalisation and the investor lookup)
  - `backend/app/routers/partners.py` (recommend and send routes), `backend/app/routers/deals.py` (`to_deal_out`, `recommendation`)
  - `backend/app/routers/invites.py` (`issue_invite` deal and note, preview, accept), `backend/app/partners.py` (`resolve_attribution`)
- **Backend tests:** `backend/tests/test_partners.py` (attribution cases), `backend/tests/api/test_recommendations_api.py` (new), `backend/tests/factories.py` if a helper is needed.
- **Frontend:**
  - `frontend/app/composables/useDeals.ts` (types, `recommendation`), `frontend/app/composables/usePartners.ts` (recommend and send calls)
  - `frontend/app/components/RecommendPanel.vue` (new)
  - `frontend/app/pages/deals/index.vue`, `frontend/app/pages/deals/[id]/index.vue`, `frontend/app/pages/invite/[token].vue`
- **Docs:** `blueprint/context/project-overview.md`.

## Data / contracts

**`deal_recommendations` table:**

| Column | Type | Notes |
| --- | --- | --- |
| `id` | uuid pk | |
| `partner_id` | fk users, `ON DELETE CASCADE`, indexed | the trusted actor: the signed-in partner, never taken from the body |
| `deal_id` | fk deals, `ON DELETE CASCADE` | |
| `kind` | `recommendation_kind` | `recommend` or `send` |
| `investor_id` | fk users, nullable, `ON DELETE CASCADE` | set at creation for `recommend`; set on acceptance for `send` |
| `recipient_email` | varchar(320), nullable | `send` only, normalised the same way invite emails are |
| `invite_id` | fk invites, nullable, `ON DELETE SET NULL` | `send` only |
| `note` | text, `server_default ''` | |
| `created_at` | timestamptz, `server_default now()` | |

- **Unique index** on `(deal_id, investor_id)` where `investor_id IS NOT NULL`. An investor has one partner, so this means one recommendation per investor per deal.
  - Duplicates map to 409 `already_recommended`.
  - On acceptance, if a recommendation for that investor and deal somehow already exists, the send row keeps `investor_id` null. Acceptance never fails on this.
- **Note:** plain text, trimmed, at most 500 characters (422 over the limit). An empty note is stored as `''`.

**Error codes:** JSON `{"detail": code}`. The UI shows the following messages.

| Code | Status | When | UI message |
| --- | --- | --- | --- |
| `deal_not_found` | 404 | the deal doesn't exist or the partner can't see it | "This deal is no longer available." |
| `deal_sold` | 409 | the deal is `sold` | "This deal has been sold." |
| `investor_not_found` | 404 | the investor isn't linked to this partner | "This investor is no longer linked to you." |
| `not_eligible` | 409 | the investor's requirements exclude the deal | "This investor can't see this deal." |
| `already_recommended` | 409 | a duplicate recommendation | "You've already recommended this deal to <name>." |
| `user_exists` | 409 | from `issue_invite` | "This person already has an account. If they're one of your investors, recommend the deal instead." |
| `invite_pending` | 409 | from `issue_invite` | "This person already has a pending invite." |
| `email_failed` | 502 | from `issue_invite`, or the recommend email failed (nothing is saved) | "We couldn't send the email. Try again." |
| `no_profile` | 404 | the partner has no profile | the unexpected-error message |
| anything else | | | the unexpected-error message |

**Success messages:** "Recommended to <name> and emailed them." and "Invite sent to <email>."

**Recommend email** (to the linked investor's account email):
- Subject: `<partner name> has recommended a deal for you on Deal Marketplace`.
- Body:
  - `<partner name> thinks you'll be interested in "<deal title>" on Deal Marketplace.`
  - The note, if any, as a quoted paragraph (the same format as the send email).
  - `View the deal here:`, then `<frontend base URL>/deals/<deal id>`.
- Plain text only. No deal data beyond the title; the investor signs in to see the rest.
- Order: insert and flush the row (a duplicate or racing recommend fails here with 409 and sends nothing), send the email, then commit. An email failure rolls back and returns 502 `email_failed`, so the partner can retry.

**Send email:**
- Subject: `<partner name> has shared a deal with you on Deal Marketplace`.
- Body:
  - `<partner name> thinks you'll be interested in "<deal title>" on Deal Marketplace.`
  - The note, if any, as a quoted paragraph.
  - The existing invite link and the 7-day validity line.
- Plain text only.

**Payloads and responses:**
- `DealOut.recommendation` is `{partner_name: str, note: str, created_at: datetime} | null`. `partner_name` is the partner profile's `display_name`.
- `InvitePreview.deal` is `{id: uuid, title: str} | null`.

**Rendering:** the note and title are user-controlled text. Render them only through text interpolation, never `v-html`.

## Testing

- **Backend:**
  - Run `docker compose exec backend pytest` (focused runs: `pytest tests/api/test_recommendations_api.py -q`).
  - Fake `send_email` the way the existing invite tests do (check `conftest.py`), so no real mail is sent.
- **Migration:** round trip on `deal_test`, plus `alembic check`.
- **Frontend:** `npm run build`. There is no unit runner. Chrome checks against the running dev stack, with Mailpit at http://localhost:8025 for the send email.

## Notes for the AI

- **Visibility:** reuse `viewer_criteria` and `deal_visible`.
  - For the partner, the deal must be visible to them (`get_visible_deal_or_404`).
  - For the investor, build their criteria with `viewer_criteria(db, investor)`, so the requirements rules from feature 19 apply unchanged.
- **Linked investors:** reuse `_linked_investors(partner_id)` from `routers/partners.py`.
- **`issue_invite`:** extend it with optional `deal` and `note` parameters that change only the subject and body. Keep the commit with the caller, and keep the rollback on email failure. Create the send row after `issue_invite` returns and before the caller commits.
- **Acceptance:** `resolve_attribution` gains a deal-aware branch. A partner inviter with a deal on the invite gives `recommend_send`. Keep the access-request branch first, as now.
- **`to_deal_out`:** keep its current callers working. Pass the investor's recommendation map from the list and detail routes.
- **Deals page:** check how `deals/index.vue` renders a card before extracting anything. If the card markup is inline, prefer a duplicated `v-for` over a filtered list to a new card component.
- **Proportionality:** no new dependencies.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":17666,"specSha256":"e12d5cd05cd0efd822bdc4fd2073d72bf35fcfea6685799ba268b221d5a5d73a","branch":"refs/heads/feature/partner-recommend-send-deal","head":"c77ef98982650a47c68e249e453b479aad12dd08","baseRef":"refs/heads/main","baseCommit":"84c45b2a7ca25c079ae206f682eb65f8b3b77b0a","sourceTree":"edfb3402c1505f494540e7b12745966ee140174a","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** c77ef98982650a47c68e249e453b479aad12dd08
**Base commit:** 84c45b2a7ca25c079ae206f682eb65f8b3b77b0a
**Base ref:** main
**Spec hash:** e12d5cd05cd0efd822bdc4fd2073d72bf35fcfea6685799ba268b221d5a5d73a
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-09T00:17:24Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-09T00:19:04Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `docker compose exec -T backend pytest -q`: pass (297 passed)
- `docker compose exec -T backend alembic check`: pass (no new upgrade operations)
- `docker compose exec -T frontend npm run build`: pass
- `alembic downgrade 0009 && alembic upgrade head` with DATABASE_URL pointed at `deal_test` only: pass (left at 0010 head)

### Evidence

- Preflight: HEAD = target, `git merge-base main HEAD` = base, spec SHA-256 matches, only findings.md and review.md differ from target; spec is tracked (no snapshot needed).
- Reviewed the full 84c45b2..c77ef98 delta (19 files): migration 0010, models, recommendations.py, visibility.py, partners/deals/invites routers, schemas, test_recommendations_api.py, test_partners.py, RecommendPanel.vue, deals index/detail pages, invite page, composables, project-overview.md.
- Security: recommend/send are partner-only (`require_roles`); investor ownership comes from `InvestorAttribution` via `_linked_investors`, never the body; deal access reuses `get_visible_deal_or_404`; `DealOut.recommendation` is filtered by `investor_id == viewer.id` and only for investors; note and title render via text interpolation (no `v-html` in frontend/app); email headers go through `EmailMessage`.
- Data integrity: recommend flushes before emailing so duplicates/races hit the partial unique index (409, no email); email failure rolls back (502, no row); send row is created in the invite's transaction; tests cover each path including a 3-way concurrent duplicate.
- Performance: one extra recommendations query per deal list/detail request; targets list is one query for investors plus one for recommendation rows.
- F-28 repair verified at project-overview.md:57 and :134; F-27 has not regressed (single `_own_profile` at partners.py:76 raising `no_profile`).

### Findings

- F-28 closed (repair verified)
- F-18, F-19 re-examined: still open at P3, unchanged by this delta
- No new findings; no P0 or P1 is open or fixed

### Remaining risk

- Check was not required and was not run; no Chrome/browser verification of RecommendPanel, the Recommended section, or the invite page was done in this review.
- Emails name the sender by `User.name` while the investor badge uses the partner profile `display_name`; if a partner sets a different display name, the two differ. The spec's "<partner name>" wording is ambiguous, so this was not recorded as a finding.
- Real SMTP delivery was not exercised (send_email is faked in tests).
- No lint, typecheck, or frontend unit test commands are configured.

## Findings

### 10/F-27 [P3] closed - Two `_own_profile` definitions in partners.py; the new routes' `no_profile` contract depends on which one wins

**File:** backend/app/routers/partners.py:245
**Found:** 2026-12-07 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `backend/app/routers/partners.py` defines `_own_profile` twice: at :76 (404 `profile_not_found`) and at :245 (404 `no_profile`). Python binds the name to the last definition, so every caller, including the earlier profile routes and the feature 10 routes (:310, :345, :381), gets `no_profile`, and the first definition is dead code. The feature 10 spec's error table and `test_partner_without_profile_gets_no_profile` rely on `no_profile`. That works only because of definition order. Removing the "duplicate" lower copy, or moving code around, would silently change the code to `profile_not_found` for every partner route. The duplicate predates this delta (it is already in 84c45b2), but the new routes depend on it. Behaviour is correct today (the full suite passes), so this is P3.
**Suggested fix:** Delete the first definition (:76-81) and keep the single `no_profile` helper. No current requirement is lost, because `profile_not_found` is unreachable today.
**Resolution:** Fixed 2026-12-07 in feature 10 Step 7: the lower duplicate was removed and the single helper (before its first caller) now raises 404 `no_profile`. `grep -c "def _own_profile"` gives 1; full suite 293 passed. Awaiting `/audit` re-review. Closed 2026-12-08 by independent review of 84c45b2..9af458c: backend/app/routers/partners.py now has exactly one `def _own_profile` (:76), defined before every caller (:89 through :374), raising 404 `no_profile`; `profile_not_found` appears nowhere in backend or frontend/app. `test_partner_without_profile_gets_no_profile` and the invite-tools `no_profile` tests pass, full suite 293 passed. The repair introduced no new defect.

### 10/F-28 [P3] closed - Overview says investors see recommendations "in-app only", but Step 8 now emails them

**File:** blueprint/context/project-overview.md:134
**Found:** 2026-12-08 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The overview is the project's source of truth. Its new `DealRecommendation (feature 10)` entry says "Investors see their recommendations in-app only (a "Recommended for you" section and a badge)". Step 8 of this feature made `POST /me/deals/{deal_id}/recommendations` email the investor (backend/app/routers/partners.py:367-379), and the spec's Out of scope records that the recommend email was pulled forward from feature 16. The overview's feature 16 line (:57) also still lists "recommended deals" as a future email. A later feature built from the overview could drop or duplicate the recommend email. Behaviour and tests are correct; this is documentation drift only.
**Suggested fix:** Change line 134 to say the investor is also emailed on Recommend, and drop "recommended deals" from feature 16 at :57 (or note it was delivered in feature 10). Update any overview hash the workflow tracks. No current requirement is lost.
**Resolution:** Fixed 2026-12-08 in feature 10 Step 9: project-overview.md now says investors get an email on Recommend as well as the in-app section and badge, and feature 16 notes that this email shipped early in feature 10. `grep -c "in-app only"` gives 0; the overview source hash still matches; full suite 297 passed. Awaiting `/audit` re-review. Closed 2026-12-08 by independent review of 84c45b2..c77ef98: blueprint/context/project-overview.md:134 now says investors see recommendations in-app and get an email on Recommend that names the deal, quotes the note and links to it; :57 notes the Recommend email shipped early in feature 10. `in-app only` no longer appears in the overview. The wording matches the shipped behaviour (backend/app/routers/partners.py `recommend_deal` emails the investor; `test_recommend_emails_the_investor` passes; full suite 297 passed). The repair introduced no new defect.

## Try it now

Run or do:

1. Sign in as `partner@example.com` and open a deal you can see, for example http://localhost:3000/deals/f749916f-8461-45b3-a4b1-037c398ffdea.
2. Under **Recommend this deal**, type a note and click **Recommend** next to Rita Request.
3. Enter a new email under **Send to someone new** and click **Send invite with this deal**, then open Mailpit at http://localhost:8025.
4. Sign in as `r1795833166@example.com` and open http://localhost:3000/deals.

Expected:

Step 2 shows "Recommended to Rita Request and emailed them.", her row changes to "Recommended <date>", and Mailpit has an email to her with the deal title, the quoted note and a link to the deal. Step 3 shows "Invite sent to <email>." and Mailpit has the email with the deal title and your note. In step 4, "Recommended for you" lists the deal, and its page shows "Recommended by Pat Partner" with the note. Afterwards, delete the test `deal_recommendations` rows and the invite created for the test email.

This proves:

Partners can recommend a deal to their linked investors or email it to someone new, and investors see who recommended it and why.
