# Feature: Sourcer dashboard

**From build-plan:** feature 12
**Build attempt:** 1
**Status:** verified
**Branch:** feature/sourcer-dashboard

## Goal

A partner's home page becomes their dashboard: their invite tools first, then the deals they've recommended or sent, the buyers they've referred, and the deals sold to their investors. The fee-share summary is left out for now, because feature 11 (which records fees) is deferred; it is added when feature 11 lands.

## In scope

- **Partner home (`/`):** partners see the dashboard instead of the current welcome card. Operators and investors keep the current home page.
- **Sections, in this order:**
  1. **Invite tools:** the existing `InviteTools` component (link, QR, share, activity), reused as-is. It stays on `/invites` too.
  2. **Recommended deals:** counts (recommended, sent, sends that joined) and the 10 most recent recommendations and sends: deal title, who it went to (investor name, or the email for a send not yet accepted), kind, date, and "Joined" for an accepted send.
  3. **Referred buyers:** the number of linked investors, how many linked in the last 30 days, and the 5 most recent (name, email, how they joined, date), with a link to `/investors` for the full list.
  4. **Attributed deals:** deals sold to the partner's linked investors, newest first (title, price, buyer, sold date), with the total count.
- **API:** one partner-only `GET /me/dashboard` read endpoint backing sections 2-4.
- **States:** loading, unexpected error and an empty state for each section.
- **Overview:** record that feature 12 shipped without the fee summary, and close the "Feature 19 vs 12" open question.

## Out of scope

- The fee-share summary and any fee data (waits for feature 11).
- Operator or investor dashboards.
- Changing `InviteTools`, the `/investors` page or `/invites`.
- Pagination or filtering beyond the fixed recent lists.
- New tables or migrations.

## Build loop

`workflow.stepReview` is `feature`: `/implement` builds every step, then presents one final review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step checkpoint commits; `/complete` makes the single feature commit. The endpoint shows investor names and emails to their partner (user data behind an ownership boundary), so independent review (`when-sensitive`) applies, and its checkpoint commit needs your approval.

## Build steps

- [x] **Step 1 - Dashboard API.**
  - `GET /me/dashboard` (partner only: 401 signed out, 403 other roles; 404 `no_profile` through `_own_profile`), in `backend/app/routers/partners.py`. Response in Data / contracts.
  - Everything is scoped by the session partner's id, never a client value:
    - **Recommendations:** `deal_recommendations` rows with `partner_id` = the partner, joined to the deal title and, when `investor_id` is set, the investor's name.
    - **Referred buyers:** `investor_attributions` for the partner, joined to users, with `source`.
    - **Attributed deals:** `completed` reservations whose investor is linked to the partner, joined to the deal and buyer; `sold_at` is the reservation's `ended_at`.
  - A fixed number of queries per request (no per-row queries). The 30-day window uses the database clock, as `invite_activity` does.
  - **Done when:** API tests cover:
    - Each section with data, newest first, the limits (10, 5) and the totals beyond them.
    - A send showing the email before acceptance, and the investor's name with `joined: true` after.
    - The 30-day count with one link inside and one outside the window.
    - Only completed reservations count as attributed deals (not pending, active, released, cancelled, expired or abandoned).
    - A rival partner's recommendations, investors and sales never appear.
    - Empty sections for a new partner.
    - 401, 403 for operator and investor, and 404 `no_profile`.
    - The full backend suite passes.

- [x] **Step 2 - Partner dashboard UI.**
  - `frontend/app/components/PartnerDashboard.vue` (new), rendered by `pages/index.vue` for partners; the operator and investor home stays as it is.
  - Page heading "Dashboard" (h1), then the four sections, each a `UCard` with an h2 and `aria-labelledby`.
  - Section 1 reuses `<InviteTools />`. Sections 2-4 load from `GET /me/dashboard` once (`usePartners().dashboard()`), with one shared loading line ("Loading your dashboard...") and an unexpected-error alert (`role="alert"`, `UNEXPECTED_ERROR`).
  - Empty states: "You haven't recommended or sent any deals yet.", "No investors are linked to you yet." (with the existing "Invite an investor" link), and "None of your investors has bought a deal yet."
  - Kind labels: "Recommended" and "Sent". How they joined: "Landing page", "Invite" and "Sent deal" for `landing_page`, `invite` and `recommend_send`. Prices use `formatPrice` from `composables/useDeals.ts`; dates as `7 Dec 2026`.
  - **Done when:** `npm run build` passes, and in Chrome as `partner@example.com`:
    - `/` shows the four sections in order, with the counts matching the database.
    - A partner with no data shows every empty state.
    - Operator and investor homes are unchanged.
    - No horizontal scroll at 390px, light and dark contrast at least 4.5:1, and no console errors.
    - Any dev data created for the check is deleted afterwards.

- [x] **Step 3 - Overview.**
  - `blueprint/context/project-overview.md`: note under feature 12 and the partner dashboard UI line that the fee summary waits for feature 11.
  - Remove the "Feature 19 vs 12" open question: the dashboard shows recent referred buyers and links to the feature 19 list. Don't change the plans.
  - **Done when:** the overview reads correctly and its source hash still matches the plans.

## Files / areas

- **Backend:** `backend/app/routers/partners.py`, `backend/app/schemas.py`; tests in `backend/tests/api/test_dashboard_api.py` (new).
- **Frontend:** `frontend/app/components/PartnerDashboard.vue` (new), `frontend/app/pages/index.vue`, `frontend/app/composables/usePartners.ts`.
- **Docs:** `blueprint/context/project-overview.md`.

## Data / contracts

**`GET /me/dashboard`** returns 200:

```json
{
  "recommendations": {
    "recommended": 3,
    "sent": 2,
    "joined": 1,
    "recent": [
      {"deal_id": "uuid", "deal_title": "str", "kind": "recommend|send",
       "recipient": "str", "joined": false, "created_at": "datetime"}
    ]
  },
  "referred_buyers": {
    "total": 7,
    "last_30_days": 2,
    "recent": [
      {"user_id": "uuid", "name": "str", "email": "str",
       "source": "landing_page|invite|recommend_send", "linked_at": "datetime"}
    ]
  },
  "attributed_deals": {
    "total": 1,
    "deals": [
      {"deal_id": "uuid", "title": "str", "price_pence": 0,
       "buyer_name": "str", "sold_at": "datetime"}
    ]
  }
}
```

- `recommendations.recent`: newest 10 by `created_at`, then id. `recipient` is the investor's name when `investor_id` is set, otherwise `recipient_email`. `joined` is true for a `send` with `investor_id` set, and always false for `recommend`.
- `recommendations.joined` counts sends with `investor_id` set.
- `referred_buyers.recent`: newest 5 by `linked_at` (`investor_attributions.created_at`), then investor id. `last_30_days` counts `linked_at > now() - 30 days`.
- `attributed_deals.deals`: every completed sale, newest `sold_at` first. MVP volumes are small, so there is no limit.
- `price_pence` is the deal's current price; the sale price snapshot arrives with feature 11's fee records.
- Errors: 401, 403 `forbidden` (the existing role check), 404 `no_profile`.

**Rendering:** deal titles, names and emails render only through text interpolation, never `v-html`. Long emails wrap (`break-all`) rather than widen the page.

## Testing

- **Backend:** `docker compose exec backend pytest` (full) and `pytest tests/api/test_dashboard_api.py -q`. Create reservations directly in the test database (no Stripe) with the existing factories.
- **Frontend:** `npm run build`. There is no unit runner. Chrome checks against the running dev stack.

## Notes for the AI

- Read-only feature: no migration, no writes and no emails.
- Reuse `InviteTools` unchanged, and the existing price and date formatting.
- Attribution is permanent first-touch, so "linked to the partner now" is the same as "linked at sale time".
- When feature 11 lands, it adds the fee-share summary to this dashboard. Don't build placeholders for it now.

## Open questions

The spec uses these defaults; confirm or change them at review, before `/implement`:

1. **"Recommended deals" on the dashboard** means the partner's own recommend and send history (feature 10 deferred it here), not a list of deals suggested to the partner.
2. **"Attributed deals"** means deals sold to the partner's investors (completed reservations), not deals currently reserved.
3. **Partner home:** the dashboard replaces the partner's home page at `/`, rather than living at a new route.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":8960,"specSha256":"cc0a9135de257bd5cf75be01d84e2e3f2d5139b259b3f71a6d9a8ede0b867ac2","branch":"refs/heads/feature/sourcer-dashboard","head":"d9b1c7803f28dc9cceb8418fad3fd1bf3777ad04","baseRef":"refs/heads/main","baseCommit":"9314aca3ccd5c4dda6968efe61af3c9c06e24c89","sourceTree":"d26ca7709aaea9396bc5ad9cc8bdeaed5364e619","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** d9b1c7803f28dc9cceb8418fad3fd1bf3777ad04
**Base commit:** 9314aca3ccd5c4dda6968efe61af3c9c06e24c89
**Base ref:** main
**Spec hash:** cc0a9135de257bd5cf75be01d84e2e3f2d5139b259b3f71a6d9a8ede0b867ac2
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-09T02:09:52Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-09T02:11:06Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `9314aca3ccd5c4dda6968efe61af3c9c06e24c89..d9b1c7803f28dc9cceb8418fad3fd1bf3777ad04` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `docker compose exec -T backend pytest -q`: pass (304 passed, 1 third-party deprecation warning)
- `docker compose exec -T frontend npm run build`: pass

### Evidence

- Freshness: `HEAD` = target, `git merge-base main HEAD` = base, tracked spec SHA-256 matches, and only `blueprint/context/review.md` differed from the target before this receipt.
- Full delta reviewed (8 files): backend/app/routers/partners.py, backend/app/schemas.py, backend/tests/api/test_dashboard_api.py, frontend/app/components/PartnerDashboard.vue, frontend/app/composables/usePartners.ts, frontend/app/pages/index.vue, blueprint/context/project-overview.md, blueprint/context/current-feature.md.
- Security: `GET /me/dashboard` uses `partner_only` plus `_own_profile`; every query filters on the session partner's id (`DealRecommendation.partner_id`, `InvestorAttribution.partner_id`); `investor_attributions.investor_id` is the primary key, so the sales join cannot duplicate or cross partners. The UI renders all user data by text interpolation (no `v-html`); emails use `break-all`.
- Performance: a fixed 7 queries per request (profile, clock, 2 counts, 2 recent lists, sales), no per-row queries; filters use indexed `partner_id` / `investor_id` columns. Sales are unbounded by spec decision.
- Tests: the new API file covers empty sections, the 10/5 limits with totals, the email-then-name send transition, the 30-day window, status filtering, rival isolation (including a recommend+send mix that distinguishes the counts), and 401/403/404. Gap recorded as F-27.
- Quality: the home page swap keeps the operator and investor views unchanged; Sign out and navigation remain in the default layout. InviteTools is reused unchanged.

### Findings

- F-27 [P3] open (added): the attributed-deals test omits the `pending` status listed in the spec. No P0 or P1 finding is open or fixed.
- Existing entries (F-02, F-04, F-05, F-06, F-09, F-12, F-13, F-17, F-18, F-19, F-24, F-25, F-26) were not re-examined this pass and are unchanged.

### Remaining risk

- Chrome/UI evidence (390px layout, contrast, console errors, counts against the dev database) was not re-run by this reviewer; Check was not required. The frontend has no unit test runner.
- No lint, format, typecheck, security-scan or performance command is configured for either app.

## Try it now

Run or do:

1. Sign in as `partner@example.com` and open http://localhost:3000/.
2. Read the page from top to bottom.
3. Sign in as `op@example.com` or `inv2@example.com` and open http://localhost:3000/.

Expected:

Step 2 shows a "Dashboard" heading, the "Your invite link" card, then "Recommended deals" (counts and the recent list), "Referred buyers" (linked total, last 30 days, the 5 most recent and "See all your investors") and "Attributed deals" (deals sold to the partner's investors, with buyer, price and sold date). The counts match the partner's data. In step 3, the operator and investor home pages are unchanged.

This proves:

Partners land on a dashboard summarising their invite tools, recommendations, referred buyers and sales. The fee-share summary waits for feature 11.
