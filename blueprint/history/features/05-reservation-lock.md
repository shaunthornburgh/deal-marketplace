# Feature: Reservation lock

**From build-plan:** feature 5
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/reservation-lock`

## Goal

An investor can reserve a deal they are allowed to see, which gives them a 72-hour exclusive window. The deal moves Available → Reserved → Sold, or back to Available on expiry, cancellation or release. The reserving investor sees a live countdown, and everyone else sees that the deal is reserved and when it may come back. In this feature a reservation takes effect immediately. Feature 6 later puts the Stripe deposit in front of it.

## In scope

- A `reservations` table with lifecycle statuses. The database guarantees one active reservation per deal and one per investor.
- Lazy expiry: a due reservation is expired the next time any reservation or deal endpoint runs (the plan rules out workers and cron).
- Investor reserve and cancel, respecting feature 4 visibility.
- Operator release and mark-sold. Sold is final.
- A 24-hour cooldown before an investor can re-reserve the same deal after their reservation on it expired or they cancelled it.
- Deal responses show the reservation state: time left for everyone, ownership for the reserver, and the reserver's identity for the operator only.
- Operator deal deletion is blocked while a deal is reserved or sold.
- UI:
  - the "Reserve for 72 hours" CTA, a live countdown and Cancel on the detail page
  - Release and Mark sold for the operator
  - "available again in …" for others
  - time left on catalogue cards

## Out of scope

- Stripe deposit, payment intents and webhooks (feature 6). There is no `deposit_status` column yet; feature 6 adds it.
- Fee records (feature 9) and the full purchase flow (feature 13).
- Expiry emails (feature 14) and any background job.
- Partners or the operator reserving. Only investors reserve.
- Reverting a Sold deal.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Reservation model, rules, and migration** - Add the `ReservationStatus` enum and `Reservation` model, and Alembic revision `0005`:
  - the table with partial unique indexes `uq_reservations_active_deal` (`deal_id WHERE status='active'`) and `uq_reservations_active_investor` (`investor_id WHERE status='active'`), with literal predicates as in F-10
  - downgrade drops the table and enum

  Add pure functions to `app/reservations.py`: `reservation_expires_at(created_at)`, `cooldown_ends_at(last_ended_at)` and `reserve_rejection(deal_status, investor_has_active, cooldown_until, now) -> str | None`, with tests.

  *Done when:*
  - `alembic upgrade head`, `downgrade -1`, then `upgrade head` all succeed, and `alembic check` shows no drift.
  - `tests/test_reservations.py` passes, covering:
    - the exactly 72h and 24h offsets
    - `deal_not_available` for reserved and sold deals
    - `already_reserving`
    - `cooldown` before the cooldown ends and `None` after it
    - the precedence order of those checks
- [x] **Step 2 - Lazy expiry, reserve, and cancel** - Add `async expire_due(db)` to `app/reservations.py`. It expires due active reservations and returns their deals to `available` in one transaction, and it runs at the start of every deal and reservation endpoint. Add `app/routers/reservations.py` with `POST /deals/{id}/reservation` (investor only) and `DELETE /deals/{id}/reservation` (the reserving investor). Reserve is atomic: a conditional `UPDATE deals SET status='reserved' WHERE id=… AND status='available'` plus the insert, in one transaction. Add `reservation` to `DealOut` (Data / contracts).

  *Done when:* pytest passes, and with curl:
  - The attributed investor reserves Manchester (201). The deal shows `reserved`, `reservation.expires_at` is 72h out and `is_mine` is true. For `inv2`, `is_mine` is false and the reserver is not identified.
  - A second reserve by anyone returns `409 deal_not_available`. The same investor reserving another deal returns `409 already_reserving`.
  - Cancel returns 204 and the deal is available. Re-reserving within 24h returns `409 cooldown` with `retry_after`.
  - Setting `expires_at` into the past with psql makes the next `GET /deals` show the deal available and the reservation `expired`.
  - Ten parallel reserve calls from two investors produce exactly one 201.
  - Partner and operator callers get 403. A deal outside the investor's scope returns 404.
- [x] **Step 3 - Operator release, mark sold, and delete guard** - Add `POST /deals/{id}/reservation/release` (operator only) and `POST /deals/{id}/sell` (operator only; requires an active reservation, sets it `completed` and the deal `sold`). `DELETE /deals/{id}` returns `409 deal_locked` while a deal is reserved or sold. *Done when:*
  - pytest passes.
  - With curl, release returns 200 and the deal is available. The investor can re-reserve immediately, because release does not start a cooldown.
  - Sell returns 200. The deal is `sold`, and reserving, releasing or selling it again returns 409.
  - Deleting a reserved or sold deal returns 409, while deleting an available one still works.
  - Investors and partners get 403 on release and sell.
- [x] **Step 4 - Reservation UI** - On `/deals/[id]`:
  - **Investor, available deal:** a "Reserve for 72 hours" button with an in-page confirm.
  - **Their own reservation:** a live countdown updating each minute ("2d 4h 13m left") and a Cancel button with an in-page confirm.
  - **Others:** "Reserved, available again in 2d 4h if not completed".
  - **Operator:** the reserver's name and email, plus Release and Mark sold, each with an in-page confirm.
  - **Sold:** a sold badge and no actions.

  Catalogue cards on reserved deals show "Back in 2d 4h". The 409 errors map to friendly messages (Data / contracts).

  *Done when:* in the browser:
  - The investor reserves Manchester, sees the countdown, cancels, and sees the cooldown message on a retry.
  - Another investor sees "Reserved…" while the deal is reserved.
  - The operator releases one reservation and marks another sold, and sold shows everywhere.
  - `npm run build` and pytest pass.
- [x] **Step 5 - Repair review findings F-14, F-15 and F-16** - Independent review of `adb180f` raised three findings:
  - **F-14 (P1):** `DELETE /deals/{id}` checks the status, then deletes without a lock. A reserve that commits in between is cascade-deleted along with the deal, after the investor already got 201. Fix: load the deal with `SELECT … FOR UPDATE` (`populate_existing`), check its status, then delete in the same transaction. A concurrent reserve's conditional update then serialises against the lock.
  - **F-15 (P3):** `PATCH /deals/{id}` skips `expire_due`. Call it first, like the other deal reads.
  - **F-16 (P3):** in `ReservationPanel.vue`, opening a confirm removes the focused trigger. Move focus to the confirm's primary button when it opens, and back to the panel heading (`tabindex="-1"`) when it closes.

  *Done when:*
  - pytest passes.
  - 60 timed reserve/delete pairs on fresh test deals never yield both a 201 reserve and a 204 delete. Each pair ends with either the deal gone and the reserve refused (404 or 409), or the deal reserved and the delete refused (409).
  - Backdating a reservation and then calling PATCH returns `reservation: null` with status `available`.
  - Keyboard check in Chrome: after Enter on "Reserve for 72 hours", the focused element is the confirm button, and after Back it is the Reservation heading.
  - `npm run build` passes.

## Files / areas

Backend (`backend/`):

- `app/models.py` - `ReservationStatus`, `Reservation`
- `alembic/versions/0005_reservations.py` - new
- `app/reservations.py` - new. Holds the pure rules, `expire_due`, and the reserve, cancel, release and sell service functions.
- `app/routers/reservations.py` - new; register it in `app/main.py`
- `app/routers/deals.py` - call `expire_due` on reads; `reservation` in `to_deal_out`; delete guard
- `app/schemas.py` - `DealReservationOut`, `ReservationActionOut`, `DealOut.reservation`
- `tests/test_reservations.py` - new

Frontend (`frontend/app/`):

- `composables/useDeals.ts` - reservation types, API calls, `formatTimeLeft`
- `pages/deals/[id]/index.vue` - actions, countdown and messages
- `pages/deals/index.vue` - "Back in …" on reserved cards

## Data / contracts

### `reservations`

| Column | Type | Rule |
| --- | --- | --- |
| `id` | uuid | v4, generated in Python |
| `deal_id` | fk deals `ON DELETE CASCADE`, indexed | |
| `investor_id` | fk users, indexed | |
| `status` | enum `reservation_status` (`active`, `expired`, `cancelled`, `released`, `completed`) | default `active` |
| `created_at` | timestamptz | server default `now()` |
| `expires_at` | timestamptz | `created_at + 72h`, computed in Python from one `now()` |
| `ended_at` | timestamptz, nullable | set when the reservation leaves `active`. For expiry it is set to `expires_at`, not to the moment the expiry was noticed |

- There is at most one `active` reservation per deal and one per investor, enforced by partial unique indexes with literal `status = 'active'` predicates.
- Status meanings:
  - `expired`: the 72h window passed.
  - `cancelled`: the investor ended it.
  - `released`: the operator ended it.
  - `completed`: the operator marked the deal sold.

### Deal status machine

| From | Event | To | Reservation |
| --- | --- | --- | --- |
| available | investor reserves | reserved | new `active` |
| reserved | 72h pass (lazy) | available | `expired` |
| reserved | investor cancels | available | `cancelled` |
| reserved | operator releases | available | `released` |
| reserved | operator marks sold | sold | `completed` |
| sold | anything | (409) | n/a |

Every transition happens in one transaction. Moving a deal from reserved to available is a conditional update that also checks the deal's current status.

### Rules (`reserve_rejection`), checked in this order

1. `deal_not_available` when the deal status is not `available`.
2. `already_reserving` when the investor has an active reservation on any deal.
3. `cooldown` when `now < cooldown_until`. `cooldown_until` is 24h after the `ended_at` of this investor's most recent reservation on this deal that ended `expired` or `cancelled`. `released` and `completed` do not start a cooldown.

### API

Every endpoint calls `expire_due` first. Errors use `{"detail": ...}`.

| Method + path | Auth | Success | Errors |
| --- | --- | --- | --- |
| `POST /deals/{id}/reservation` | investor whose scope includes the deal | `201 ReservationActionOut` | 401, 403 (not an investor), `404 deal_not_found` (missing or out of scope), `409 {"detail":"deal_not_available"}`, `409 {"detail":"already_reserving"}`, `409 {"detail":"cooldown","retry_after":"<iso>"}` |
| `DELETE /deals/{id}/reservation` | the investor holding the active reservation | `204` | 401, 403, `404 reservation_not_found` (no active reservation of theirs on this deal) |
| `POST /deals/{id}/reservation/release` | operator | `200 ReservationActionOut` | 401, 403, 404, `409 no_active_reservation` |
| `POST /deals/{id}/sell` | operator | `200 ReservationActionOut` | 401, 403, 404, `409 no_active_reservation` (this also covers already sold) |
| `DELETE /deals/{id}` | operator | `204` (available deals only) | existing errors, plus `409 deal_locked` |

- The cooldown 409 body is `{"detail": "cooldown", "retry_after": "<ISO-8601 UTC>"}`. Use a `JSONResponse` or a custom exception so that `detail` stays a string.
- `ReservationActionOut` = `{deal_id, status (deal), reservation_status, expires_at, ended_at}`.
- `DealOut.reservation`: `null` unless the deal has an active reservation. When it does:
  - `expires_at` (everyone)
  - `is_mine` (boolean, true only for the reserving investor)
  - `reserved_by`: `{id, name, email}` for the operator, `null` for everyone else
- Trusted actor: `get_current_user`. The reserving investor comes from the session, never from the body.

### Frontend messages

| Error | Message |
| --- | --- |
| `deal_not_available` | "Someone has just reserved this deal." (then the deal is reloaded) |
| `already_reserving` | "You already have an active reservation. Cancel it or let it finish first." |
| `cooldown` | "You can reserve this deal again in {time}." |
| `no_active_reservation` | "This reservation has already ended." (then the deal is reloaded) |
| `deal_locked` | "Reserved or sold deals can't be deleted." |

- Anything else shows the generic unexpected-error message.
- `formatTimeLeft(ms)` returns `"{d}d {h}h {m}m"`. Days are dropped at 0, and anything under a minute shows "less than a minute". A countdown that reaches 0 reloads the deal.

## Testing

`docker compose exec backend pytest` is the gate. The new tests cover:

- the expiry and cooldown offsets
- every branch of `reserve_rejection`
- the ordering of those checks

`expire_due`, the endpoints and the concurrency guarantee are checked with curl and psql, including ten parallel reserve calls. The UI is checked in Chrome. Report exactly what ran.

## Notes for the AI

- The concurrency guarantee rests on the conditional deal update plus the partial unique indexes. Catch `IntegrityError` on the insert and turn it into the matching 409 (`already_reserving` or `deal_not_available`). Never produce a 500 from a race.
- `expire_due` runs as one statement pair: `UPDATE reservations … SET status='expired', ended_at=expires_at WHERE status='active' AND expires_at <= now() RETURNING deal_id`, then `UPDATE deals SET status='available' WHERE id = ANY(:ids) AND status='reserved'`. Commit it before the endpoint's own work so the endpoint sees the released deals.
- Use the database's `now()` for expiry comparisons. The pure functions take `now` as a parameter so tests need no clock.
- Visibility from feature 4 applies to reserving: reuse `get_visible_deal_or_404`.
- Keep reservation logic out of `routers/deals.py`, apart from calling `expire_due`, building `reservation` in `to_deal_out`, and the delete guard.
- In-page confirms only (no `window.confirm`), always-rendered `aria-live` status, and no `aria-live` on `v-if` elements. The countdown text sits in an element without `aria-live`, so it doesn't announce every minute.
- Clear the countdown interval when the page unmounts.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":14535,"specSha256":"163f5e29f75466a09a251a41ebc8015d6adbec85dcf594fb65cafcf40a36f0cd","branch":"refs/heads/feature/reservation-lock","head":"8374f48fece1ade019b2f76d5961e79560195cb9","baseRef":"refs/heads/main","baseCommit":"a50e64a1cad6b34a44b1f9b775086843594dd175","sourceTree":"790697b6358ae43cdb1d7dd6e627465841cfcb3f","landing":"local-merge","absentOptional":[]} -->

## Findings

### 5/F-14 [P1] closed - Deal delete guard is check-then-act, so a concurrent reserve is silently cascade-deleted

**File:** backend/app/routers/deals.py:174
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `delete_deal` reads the deal, checks `status != available` in Python, then issues an unconditional ORM `DELETE ... WHERE id = :id`. If an investor's reserve commits between that read and the DELETE, the DELETE waits on the row lock, then proceeds and `ON DELETE CASCADE` removes the new active reservation. The investor got `201` and the operator got `204`; the reservation is gone. This breaks the spec rule "Operator deal deletion is blocked while a deal is reserved" and the "every transition is a conditional update" contract. Reproduced locally: 4 of 60 timed reserve/delete pairs on fresh test deals returned `201`/`204`, and psql showed zero remaining rows for both the deals and their reservations. Feature 6 will attach Stripe deposits to these rows, which makes the loss worse.
**Suggested fix:** Make the guard atomic. Either lock the row before the check (`select(Deal).where(Deal.id == deal_id).with_for_update()`, then check status), or delete conditionally (`delete(Deal).where(Deal.id == deal_id, Deal.status == DealStatus.available).returning(Deal.id)`) and map no row to `409 deal_locked` or `404` by re-reading. No current requirement is lost.
**Resolution:** Fixed in feature 5 spec Step 5. `delete_deal` now loads the deal with `SELECT … FOR UPDATE` (`populate_existing`), checks its status, and deletes in the same transaction. A concurrent reserve's conditional `UPDATE … WHERE status='available'` either commits first, which makes the delete return 409 `deal_locked`, or waits and then finds no row and refuses. Live check: 60 simultaneous pairs gave 59 × (409 reserve, 204 delete) and 1 × (201, 409). 40 pairs with the delete staggered 0–20 ms gave 30 × (201, 409) and 10 × (409, 204). There were 0 cases of 201 plus 204, no orphaned reservations, and no 500s. Closed 2026-11-28 by independent review of `8374f48`: `delete_deal` (backend/app/routers/deals.py:173-188) runs `expire_due`, then `SELECT … FOR UPDATE` with `populate_existing`, checks status, and deletes in one transaction; the reserve path's conditional `UPDATE … WHERE status='available'` (backend/app/reservations.py:103-111) serialises on the same row lock. Re-ran the race: 60 simultaneous pairs gave 60 × (409, 204); 80 pairs staggered 1-25 ms gave 76 × (201, 409) and 4 × (409, 204); 60 pairs staggered 2-6 ms gave 59 × (201, 409) and 1 × (409, 204); 120 pairs staggered 0.2-1.8 ms gave 58 × (201, 409) and 62 × (409, 204); 40 pairs with the reserve delayed 1-8 ms gave 40 × (404, 204). Total 360 pairs, 0 × (201, 204), 0 × 5xx, and every 201 was followed by a GET showing the deal reserved with a reservation. Deterministic check with psql holding the deal row lock: reserve queued first gave 201 then delete 409 `deal_locked`; delete queued first gave 204 then reserve 409 `deal_not_available`. psql afterwards: 0 reserved deals without an active reservation, 0 active reservations on non-reserved deals. The repair introduced no new defect.

### 5/F-15 [P3] closed - PATCH /deals/{id} skips lazy expiry and can return a past-due reservation

**File:** backend/app/routers/deals.py:150
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec says a due reservation is expired "the next time any reservation or deal endpoint runs". `update_deal` (and `create_deal` and the photo endpoints) do not call `expire_due`. `update_deal` returns a `DealOut` with `reservation`, so after the window passes it can report a `reserved` deal with an `expires_at` in the past until another endpoint runs. The next GET corrects it, so the impact is cosmetic.
**Suggested fix:** Call `await expire_due(db)` at the start of `update_deal`, which is the only remaining endpoint that returns reservation state. No current requirement is lost.
**Resolution:** Fixed in feature 5 spec Step 5. `update_deal` calls `await expire_due(db)` first. Live check: after backdating a reservation, `PATCH /deals/{id}` returned `status: available` and `reservation: null`. Closed 2026-11-28 by independent review of `8374f48`: `update_deal` calls `expire_due` first (backend/app/routers/deals.py:156). Reproduced: after backdating an active reservation, PATCH returned `available` with `reservation: null`, and psql showed the reservation `expired` with `ended_at = expires_at`. `create_deal` and the photo endpoints still skip `expire_due`, but none of them returns reservation state, so nothing observable depends on it.

### 5/F-16 [P3] closed - Reservation confirm removes the focused trigger button, so keyboard focus is lost

**File:** frontend/app/components/ReservationPanel.vue:98
**Found:** 2026-11-28 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The Reserve, Cancel, Mark sold and Release buttons (lines 98, 106-107, 116) are rendered with `v-if="!confirming"`. Activating one removes it from the DOM, and focus is not moved to the in-page confirm (`role="alertdialog"`, line 120), so keyboard and screen-reader users land on `<body>` and must tab back through the page. "Back" (line 127) has the same problem in reverse.
**Suggested fix:** When `confirming` is set, move focus to the confirm's primary button with a template ref and `nextTick`, and return focus to the trigger on Back. Alternatively keep the triggers rendered and disabled. No current requirement is lost.
**Resolution:** Fixed in feature 5 spec Step 5. `ReservationPanel.vue` watches `confirming`. When a confirm opens, focus moves to its primary button through a template ref and `nextTick`. When it closes, focus moves to the Reservation heading (`tabindex="-1"`). Checked in Chrome: Enter on the Reserve trigger focused the confirm's "Reserve for 72 hours" button inside the alertdialog, and Back focused `#reservation-heading`. `npm run build` passes. Closed 2026-11-28 by independent review of `8374f48` on code inspection: `watch(confirming)` plus `nextTick` focuses `confirmButton` on open and the `tabindex="-1"` heading on close (frontend/app/components/ReservationPanel.vue:36-45, 98, 133). This covers Back, success and error closes. The reviewer did not re-run the Chrome keyboard check or `npm run build`; see the review receipt's Remaining risk.

## Independent review

**Status:** passed
**Target commit:** 8374f48fece1ade019b2f76d5961e79560195cb9
**Base commit:** a50e64a1cad6b34a44b1f9b775086843594dd175
**Base ref:** main
**Spec hash:** 163f5e29f75466a09a251a41ebc8015d6adbec85dcf594fb65cafcf40a36f0cd
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-28T03:42:45Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-28T03:47:00Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD, merge base and spec hash match the request; only review.md and findings.md differ)
- `docker compose exec backend pytest`: pass (132 passed)
- `docker compose exec backend alembic check`: pass (no new upgrade operations); `alembic current`: 0005 (head)
- Reserve/delete race script (stdlib threads plus barrier, fresh test deals, 360 pairs at 0, 0.2-1.8, 1-25 and 2-6 ms delete stagger and 1-8 ms reserve stagger): pass (0 × 201+204, 0 × 5xx)
- Deterministic lock-queue test (psql holds `FOR UPDATE` on the deal, then reserve and delete queue in both orders): pass
- psql invariant queries (reserved deals without an active reservation; active reservations on non-reserved deals): pass (0 and 0)
- curl functional pass (redaction per role, 403s, cancel by a non-owner, backdate then PATCH, cooldown `retry_after`, 10 parallel reserves, Sold final): pass
- `npm run build`: not run (would write build output into the checkout, and the reviewer may write only review.md and findings.md)

### Evidence

- Full delta `a50e64a..8374f48` reviewed: migration 0005, models, `app/reservations.py`, `routers/reservations.py`, `routers/deals.py`, schemas, tests, `ReservationPanel.vue`, `useDeals.ts`, the deal detail page and the catalogue page.
- Race outcomes: simultaneous 60 × (409, 204); 1-25 ms 76 × (201, 409) and 4 × (409, 204); 2-6 ms 59 × (201, 409) and 1 × (409, 204); 0.2-1.8 ms 58 × (201, 409) and 62 × (409, 204); reserve delayed 40 × (404, 204). After every 201, a GET showed the deal reserved with its reservation.
- Lock-queue test: reserve first gave 201 then delete 409 `deal_locked`; delete first gave 204 then reserve 409 `deal_not_available`.
- Redaction: `reserved_by` is set only for the operator. The reserver gets `is_mine: true`; another investor and the partner get `is_mine: false` and `reserved_by: null`, on both the detail and list endpoints.
- 10 parallel reserves from two investors gave 1 × 201 and 9 × 409. A backdated reservation became `expired` with `ended_at = expires_at`, and PATCH returned `available` with `reservation: null`. Re-reserving then returned 409 `cooldown` with `retry_after` 24h after `ended_at`. After sell, sell, release, delete and reserve each returned 409.
- Lock ordering (reserve, cancel, release, sell, expire_due, delete) inspected for deadlock and lost-update paths; none found.

### Findings

- F-14 [P1] closed (repair verified by race re-run)
- F-15 [P3] closed
- F-16 [P3] closed (code inspection)
- F-17 [P3] open: `reservations.created_at` has no server default, contrary to the spec's data contract

### Remaining risk

- `npm run build` was not run by the reviewer, and the F-16 Chrome keyboard check was not re-run. F-16 was closed on code inspection plus the builder's recorded evidence.
- No automated tests cover `expire_due`, the endpoints or the concurrency guarantee. The spec assigns these to curl and psql checks, which the reviewer re-ran manually.
- `create_deal` and the photo endpoints do not call `expire_due`. Nothing they return depends on it.
- Reviewer-created sold test deal "RACEREVIEW func2" (id 585b2683-b01a-4bed-8585-9f0b1919dba0) remains, because sold deals cannot be deleted. All other reviewer test deals were deleted.

## Try it now

Run or do:

1. Sign in as `e1795833104@example.com` (request a link at http://localhost:3000/login, open it from Mailpit at http://localhost:8025).
2. Open http://localhost:3000/deals/f749916f-8461-45b3-a4b1-037c398ffdea (Manchester retail parade), click **Reserve for 72 hours**, then confirm.

Expected:

The Reservation panel shows "You hold this deal. 2d 23h 59m left." (or 3d 0h 0m with clock skew) and a **Cancel reservation** button; Status shows `reserved`, and `/deals` shows "Your reservation · … left" on the card.

This proves:

An investor can reserve a visible deal for an exclusive 72-hour window, and the deal's status and countdown update immediately.
