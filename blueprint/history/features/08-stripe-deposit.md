# Feature: Stripe deposit

**From build-plan:** feature 8
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/stripe-deposit`

## Goal

Reserving a deal now requires a £1,000 deposit, taken as a card hold through Stripe Checkout. Clicking Reserve holds the deal for the investor while they pay on Stripe's hosted page. Stripe's webhook confirms the hold and starts the 72-hour window. The hold is captured when the operator marks the deal sold, and voided when the reservation is cancelled, released or expires. This completes feature 5's reservation lock.

Decisions already made (user, 2026-12-06):

- **Amount:** a fixed £1,000 (`100000` pence, GBP) for every deal.
- **Money flow:** a card hold (manual capture). Sell captures the hold. Cancel, release and expiry void it, so no money moves and there are no refunds.
- **Checkout UI:** a Stripe Checkout redirect (hosted page). Card data never touches this app, and there is no new frontend dependency.
- **Pending hold:** Reserve creates a pending reservation that blocks other investors while the investor pays. The webhook turns it active. An unpaid hold lapses on its own.

## In scope

- **New dependency:** the `stripe` Python SDK, pinned in `backend/requirements.txt`.
  - New settings: `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`, both defaulting to empty.
  - Compose passes them through from a gitignored root `.env`.
  - A new `.env.example` lists them blank.
- **Reservation lifecycle:**
  - New reservation statuses `pending` and `abandoned`.
  - A new `deposit_status` column.
  - Stripe Checkout Session and PaymentIntent ids are stored on the reservation.
- **`POST /deals/{id}/reservation`:**
  - Creates a `pending` reservation, which puts the deal in `reserved` status.
  - Creates a Checkout Session with a manual-capture PaymentIntent and returns its `checkout_url`.
  - If the investor already has a pending reservation on the same deal, it resumes that one.
- **Pending lapse:** a pending reservation lapses after 35 minutes, becomes `abandoned` and frees the deal.
- **Cancelling a pending reservation:** the investor's `DELETE` on a pending reservation also makes it `abandoned` and frees the deal. It does not start the 24-hour cooldown.
- **`POST /stripe/webhook`:**
  - Verifies Stripe's signature.
  - Handles `checkout.session.completed` (pending becomes active, and the deposit becomes held).
  - Handles `checkout.session.expired` (pending becomes abandoned).
  - A paid session for a reservation that is no longer pending gets its hold voided.
  - Duplicate events do nothing.
- **Deposit on end:**
  - Sell captures the hold. If capture fails, nothing changes and the request returns a 502.
  - Cancel, release and expiry of an active reservation void the hold after commit, as a best-effort sweep that retries on later requests.
- **Deal output:** `DealOut.reservation` gains `status` (`pending` or `active`). Pending reservations count as the deal's current reservation everywhere the active one does now.
- **ReservationPanel:**
  - Shows the deposit wording.
  - Adds the redirect to Stripe and the pending state ("Continue to payment" / "Cancel").
  - Handles the return messages for success (polling until active) and cancelled payments.
  - Shows the new error messages.
- **Docs and plans:**
  - AGENTS.md gets a short Stripe test-mode setup section.
  - The project plan records the deposit decisions, and the overview is updated from it, which clears the "Deposit amount" gap.

## Out of scope

- Full purchase payments (feature 15) and fee records (features 11 and 12).
- Live keys and production deployment, or anything beyond test mode.
- Emails about payments or expiry (feature 16).
- A scheduled worker. Expiry and deposit release stay lazy, on access, as in feature 5.
- An operator-editable deposit amount, or a per-deal amount.
- Stripe Customers, saved cards, receipts, or a Stripe-hosted billing portal.
- Sending the investor's email or name to Stripe. Checkout collects what it needs itself.
- Installing the Stripe CLI or pulling its Docker image. The user runs `stripe listen` themselves when they want live webhooks.

## Build loop

- `workflow.stepReview: feature`: build all steps, then present one final review packet.
- `workflow.checkpointCommits: disabled`: no per-step checkpoint commits. `/complete` makes the single feature commit.
- Independent review is selected (`when-sensitive`): this feature covers payments, a migration, an unauthenticated webhook and secrets. Its checkpoint commit needs explicit approval when `/implement` reaches it.

## Build steps

- [x] **Step 1 - Data, settings and the Stripe seam.**
  - **Migration `0008_stripe_deposit`:**
    - Add `pending` and `abandoned` to `reservation_status` (`ALTER TYPE ... ADD VALUE` inside `op.get_context().autocommit_block()`, because the new values are used in index predicates afterwards).
    - Create enum `deposit_status` (`pending`, `held`, `captured`, `released`).
    - Add nullable `reservations.deposit_status`, `stripe_checkout_session_id varchar(255) unique` and `stripe_payment_intent_id varchar(255) unique`.
    - Recreate `uq_reservations_active_deal` and `uq_reservations_active_investor` with the predicate `status IN ('pending', 'active')`.
    - Downgrade: map `pending` and `abandoned` rows to `expired`, restore the `'active'` predicates, drop the columns and the `deposit_status` type, and rebuild `reservation_status` without the two values (rename, create, alter column using a text cast, drop).
  - **Models:**
    - Update `Reservation` and its enums.
    - `Deal.active_reservation` becomes `status IN ('pending', 'active')`; keep the attribute name.
  - **Settings:** `stripe_secret_key: str = ""` and `stripe_webhook_secret: str = ""` in `backend/app/config.py`. Add `STRIPE_SECRET_KEY: ${STRIPE_SECRET_KEY:-}` and `STRIPE_WEBHOOK_SECRET: ${STRIPE_WEBHOOK_SECRET:-}` to the compose backend environment. Add a root `.env.example` with both keys blank.
  - **Dependency:** pin the current `stripe` release in `backend/requirements.txt`, then rebuild the backend image.
  - **New `backend/app/payments.py`:** the only module that imports `stripe`.
    - `DEPOSIT_PENCE = 100_000`
    - `payments_configured()`
    - `create_checkout(reservation_id, deal_id, deal_title, expires_at) -> (session_id, url)`
    - `checkout_url(session_id) -> str | None` (the URL while the session is open, else None)
    - `expire_checkout(session_id)` (best effort)
    - `payment_intent_status(pi_id) -> str`
    - `void(pi_id)`
    - `capture(pi_id)`
    - `verify_event(payload: bytes, signature: str) -> dict`
    - Every Stripe error is raised as one `PaymentError`. Uses `stripe.StripeClient(settings.stripe_secret_key)`, built on demand.
  - **Done when:** `alembic upgrade head`, then `downgrade 0007`, then `upgrade head` all succeed on `deal_test`, and `alembic check` is clean. Existing tests still pass (still 210). The rebuilt image imports `stripe`.

- [x] **Step 2 - Reserve creates a pending hold and a Checkout Session.**
  - **New constants in `backend/app/reservations.py`:**
    - `PENDING_WINDOW = timedelta(minutes=35)`
    - `CHECKOUT_WINDOW = timedelta(minutes=31)`. Stripe requires a session to stay open at least 30 minutes, so the session always closes before the hold does.
  - **`reserve`:**
    - If payments aren't configured, return 503 `payments_unavailable` before any database change.
    - If the investor already has a pending reservation on this deal, return 200 with a fresh `checkout_url` from `checkout_url(session_id)`. If the session is no longer open, abandon the reservation, free the deal and go on as a new reserve.
    - Otherwise run the existing rejection checks and conditional deal lock unchanged, then insert `status=pending`, `deposit_status=pending` and `expires_at=now+PENDING_WINDOW`, and flush.
    - Call `create_checkout`:
      - Mode `payment`.
      - One GBP line item of `DEPOSIT_PENCE`, named "Reservation deposit: {deal title}".
      - `payment_intent_data.capture_method="manual"`.
      - `metadata.reservation_id` on both the session and the PaymentIntent.
      - `client_reference_id = reservation id`.
      - `expires_at = now + CHECKOUT_WINDOW`.
      - `success_url = {FRONTEND_BASE_URL}/deals/{deal_id}?reserve=success`.
      - `cancel_url = {FRONTEND_BASE_URL}/deals/{deal_id}?reserve=cancelled`.
    - Store the session id and commit. On `PaymentError`, roll back (the deal stays available) and return 502 `payment_provider_error`.
    - Return 201 with `ReservationActionOut` plus `checkout_url`.
  - **`ReservationActionOut`** gains `checkout_url: str | None = None`.
  - **`expire_due`:** pending reservations past `expires_at` become `abandoned`, with `ended_at = expires_at`, and free their deals. There is no Stripe call, because the session has already expired.
  - **`cancel`:**
    - The investor's own pending reservation becomes `abandoned` and frees the deal, then `expire_checkout` runs after commit, best effort. It returns 204 and starts no cooldown.
    - An active one stays `cancelled`, as now.
    - The cooldown query is unchanged: `expired` and `cancelled` only.
  - **`release` and `sell`:** still act only on `active`. A pending reservation returns 409 `no_active_reservation`.
  - **Deal output:** `DealReservationOut` gains `status: ReservationStatus` (pending or active).
  - **Done when:** focused tests (with `payments` monkeypatched) pass for:
    - a 201 with the URL and a pending, reserved deal
    - a 503 when not configured, with no rows written
    - a 502 rolling back, with the deal still available
    - a second investor getting 409 `deal_not_available` while pending
    - a resume returning 200 with the same reservation
    - a lapse after 35 minutes becoming abandoned, with no cooldown and a re-reserve allowed
    - cancel of a pending reservation becoming abandoned with no cooldown
    - `release` and `sell` on a pending reservation returning 409
    - `DealOut.reservation.status`
    - The existing reservation API tests are updated to activate through a test helper instead of assuming `POST` makes the reservation active.

- [x] **Step 3 - Webhook.**
  - **New router `backend/app/routers/stripe_webhook.py`:** `POST /stripe/webhook`, no auth, included in `main.py`. It reads the raw body and the `Stripe-Signature` header and calls `verify_event`.
    - A missing secret, bad signature or bad payload returns 400 `invalid_signature`.
    - Handled events return 200 `{"received": true}`. Other event types also return 200 and are ignored.
  - **`checkout.session.completed`:** find the reservation by session id, locked `FOR UPDATE`. An unknown session returns 200 and is ignored. Read `payment_intent` from the session.
    - **The reservation is pending, not past its expiry, and the PaymentIntent status is `requires_capture`:**
      - Set `status=active`, `deposit_status=held` and `stripe_payment_intent_id`.
      - Set `expires_at = now + 72h`, so the window starts when the hold is confirmed.
      - Leave `created_at` unchanged, and commit.
    - **The reservation is pending but the PaymentIntent isn't `requires_capture`:** leave it pending and log it. The hold lapses normally.
    - **The reservation is not pending (abandoned, cancelled or lapsed):**
      - Store the PaymentIntent id, call `void(pi)` and set `deposit_status=released`.
      - If the void fails, set `deposit_status=held` so the release sweep retries it.
      - The reservation never becomes active.
    - **The reservation is already active with the same PaymentIntent:** do nothing (duplicate event).
  - **`checkout.session.expired`:** if the reservation is pending, mark it `abandoned`, set `ended_at=now` and free the deal. Otherwise do nothing.
  - **Done when:** API tests post payloads signed with a test secret (HMAC-SHA256 in the `t=...,v1=...` header, computed in the test) and cover:
    - a bad or missing signature returning 400 with no change
    - completed turning pending into active, with the 72-hour expiry and the deposit held
    - a duplicate completed event changing nothing
    - completed for an abandoned reservation calling `void`, with the deposit released and the deal untouched
    - completed with the PaymentIntent not in `requires_capture` leaving it pending
    - expired turning pending into abandoned and freeing the deal
    - an unknown session or event type returning 200 with no change

- [x] **Step 4 - Capture on sell, void on every other end.**
  - **`sell`:** under the row lock, if the reservation has a held deposit, call `capture(pi)` before changing state. On `PaymentError`, roll back and return 502 `payment_provider_error`; the reservation stays active and the deal reserved. On success, set `deposit_status=captured` and end the reservation as now. A reservation with no deposit (legacy rows from before this feature) sells as before.
  - **New `release_deposits(db)` in `reservations.py`:**
    - Selects reservations whose status is `expired`, `cancelled`, `released` or `abandoned` and whose `deposit_status` is `held`, at most 20 per call.
    - Calls `void(pi)` for each, setting `deposit_status=released` on success and leaving it `held` on `PaymentError`, which is logged.
    - Commits.
    - Runs at the end of `expire_due` (after its commit), and after `cancel` and `release` commit.
    - A failed void never fails the request. Stripe also releases uncaptured holds on its own after 7 days, which is the fallback.
  - **Done when:** tests cover:
    - sell capturing and recording `captured`
    - a capture failure returning 502 with nothing changed
    - cancel, release and lazy expiry each voiding and recording `released`
    - a void failure keeping `held` while the request still succeeds, then a later request retrying it
    - a legacy reservation with no deposit selling and releasing without Stripe calls

- [x] **Step 5 - ReservationPanel and the return flow.**
  - **`useDeals.ts`:** `DealReservation.status` (`'pending' | 'active'`), and `reserve` returns `{ checkout_url }`.
  - **ReservationPanel, investor with no reservation:**
    - Help text: "Reserving gives you an exclusive 72-hour window. You authorise a £1,000 hold on your card through Stripe. It is only charged if the sale completes, and released otherwise."
    - The confirm title becomes "Reserve this deal? You'll continue to Stripe's secure page to place a £1,000 hold on your card."
    - The confirm button becomes "Continue to payment". On success it sets `window.location.href = checkout_url`, and the button stays busy as "Opening Stripe...".
  - **Own pending reservation:**
    - Shows "Waiting for your payment. This deal is held for you for {timeLeft}."
    - The "Continue to payment" button calls `reserve` again and redirects.
    - The "Cancel" confirm reads "Stop reserving? The deal becomes available to others again." with the button "Stop reserving". The done message is "You stopped reserving this deal."
  - **Own active reservation:** add "Your £1,000 deposit is held on your card." The cancel confirm text becomes "Cancel your reservation? Your £1,000 hold is released, and you will not be able to reserve this deal again for 24 hours."
  - **Operator viewing a pending reservation:** "Payment in progress by {name} ({email}). Held for {timeLeft}." No Sell or Release buttons.
  - **Others viewing a pending reservation:** the existing "Reserved, available again in..." text.
  - **Return from Stripe:** on mount, read `route.query.reserve` and remove it with `router.replace`, keeping the path.
    - **`success`:** show "Payment authorised. Confirming your reservation..." and emit `changed` every 2 seconds, up to 10 times, until `reservation.status === 'active'` and `is_mine`. Then show "Reserved. You have 72 hours." If it is still pending after that, show "Still confirming your payment. Refresh this page in a minute."
    - **`cancelled`:** show "Payment not completed. This deal is held for you for {timeLeft}." when the investor's pending reservation still exists. Otherwise show "Payment not completed."
  - **New error messages:**
    - `payments_unavailable`: "Payments aren't set up yet. Try again later."
    - `payment_provider_error`: "We couldn't reach the payment provider. Try again." (for reserve and sell)
  - **Accessibility:** status messages keep using the always-rendered `aria-live` paragraph. Focus behaviour is unchanged (F-16).
  - **Done when:**
    - `npm run build` passes.
    - In Chrome, with Stripe not configured: Reserve shows the `payments_unavailable` message.
    - With test keys and `stripe listen` running (user-provided), as an investor: Reserve redirects to checkout.stripe.com. Paying with Stripe's published test card `4242 4242 4242 4242` returns to the deal, which shows Confirming, then "Reserved. You have 72 hours." with the deposit line.
    - The operator sees "Reserved by...". Mark sold shows "Deal marked as sold", and the Stripe test dashboard shows the PaymentIntent captured.
    - Starting a second reserve and pressing Back on Stripe shows the cancelled message and the pending state. "Stop reserving" frees the deal.
    - No horizontal scroll at 390px, and light and dark contrast are clean, as in the existing checks.
    - If test keys aren't available, the live part is reported as not run.

- [x] **Step 6 - Docs and plan decision.**
  - **AGENTS.md Commands:** a short "Stripe (test mode)" subsection:
    - Copy `.env.example` to `.env` and set `STRIPE_SECRET_KEY=sk_test_...`.
    - Run `stripe listen --forward-to localhost:8000/stripe/webhook` and put the printed `whsec_...` in `STRIPE_WEBHOOK_SECRET`.
    - Run `docker compose up -d backend` to reload the env.
    - Without keys, Reserve answers "Payments aren't set up yet".
  - **`blueprint/project-plan.md`:** record the deposit decisions next to the reservation lock: £1,000 fixed, a card hold captured on sale and voided otherwise, Stripe Checkout, and a 35-minute pending hold.
  - **Overview:** update `project-overview.md` to match. Reservation data model: `status` (`pending` | `active` | `expired` | `cancelled` | `released` | `completed` | `abandoned`), `deposit_status` (`pending` | `held` | `captured` | `released`), and the Stripe ids. Remove the "Deposit amount" gap, and recompute the source hash with the checkbox-normalised contract.
  - **Done when:** the docs read correctly, and the overview hash matches `ohash` over the updated plans.

- [x] **Step 7 - Repair F-22 and F-23: safe capture retry and a sweep that cannot be blocked.**
  - **`backend/app/payments.py`:**
    - New `PaymentUnavailable(PaymentError)` for connection errors and timeouts (`stripe.APIConnectionError`).
    - New `DepositCaptured(PaymentError)` for a void that finds the intent already `succeeded`.
    - **`capture`:** on a Stripe error, it checks `payment_intent_status`: `succeeded` counts as captured; otherwise it raises (as `PaymentUnavailable` for a connection error). No idempotency key: Stripe replays a stored result for 24 hours, which could repeat a transient failure.
    - **`void`:** a connection error raises `PaymentUnavailable` without a status check. Otherwise it checks the status: `canceled` counts as released, and `succeeded` raises `DepositCaptured`.
  - **`release_deposits`:**
    - Each held row is tried on its own: a `PaymentError` is logged and the sweep moves to the next row.
    - Only `PaymentUnavailable` stops the sweep, because Stripe is unreachable.
    - `DepositCaptured` records `deposit_status=captured` and logs an error. The investor was charged on an ended reservation, so the operator must refund it in Stripe, and the row leaves the retry loop.
  - **Done when:**
    - Tests with a fake Stripe client cover `capture` succeeding after an ambiguous error, `capture` still failing for other statuses, and `void`'s three outcomes.
    - Sweep tests cover a failing first row with the second still released, a connection failure stopping the sweep, and an already-captured hold recorded as `captured`.
    - The full backend suite passes.

## Files / areas

- **Backend:**
  - `backend/requirements.txt`, `backend/app/config.py`, `backend/app/payments.py` (new), `backend/app/models.py`, `backend/app/reservations.py`, `backend/app/routers/reservations.py`, `backend/app/routers/stripe_webhook.py` (new), `backend/app/routers/deals.py` (`_reservation_out`), `backend/app/main.py`, `backend/app/schemas.py`
  - `backend/alembic/versions/0008_stripe_deposit.py`
- **Backend tests:** `backend/tests/test_reservations.py`, `backend/tests/api/test_reservations_api.py`, `backend/tests/api/test_stripe_webhook_api.py` (new), `backend/tests/factories.py`, `backend/tests/conftest.py` (a fake-payments fixture)
- **Frontend:** `frontend/app/components/ReservationPanel.vue`, `frontend/app/composables/useDeals.ts`
- **Root and docs:** `docker-compose.yml`, `.env.example` (new), `AGENTS.md`, `blueprint/project-plan.md`, `blueprint/context/project-overview.md`

## Data / contracts

- **`reservations` table:**
  - `status` enum: `active | expired | cancelled | released | completed | pending | abandoned`.
  - `deposit_status` enum: `pending | held | captured | released`, nullable. Null means a legacy reservation with no deposit.
  - `stripe_checkout_session_id` and `stripe_payment_intent_id`: `varchar(255)`, nullable, unique.
  - The partial unique indexes on `deal_id` and on `investor_id` use `status IN ('pending','active')`.
- **Status transitions:**
  - `pending` → `active` (webhook) | `abandoned` (lapse, session expired, or investor cancel).
  - `active` → `expired` | `cancelled` | `released` | `completed`, as before.
  - Deal status: `reserved` while the reservation is pending or active.
- **Deposit transitions:**
  - `pending` → `held` (webhook) or `released` (a late payment for a non-pending reservation is voided).
  - `held` → `captured` (sell) or `released` (void).
  - Abandoned reservations that were never paid keep `deposit_status=pending`. There is nothing to release.
- **`POST /deals/{id}/reservation`** (investor):
  - 201 for new, 200 for a resume: `{deal_id, status, reservation_status: "pending", expires_at, ended_at: null, checkout_url}`.
  - Errors: 409 `deal_not_available` | `already_reserving` | `cooldown` (+`retry_after`); 503 `payments_unavailable`; 502 `payment_provider_error`; 404 for a deal the investor can't see.
- **`DELETE /deals/{id}/reservation`** (investor): 204 for an own pending or active reservation; 404 `reservation_not_found`.
- **`POST /deals/{id}/sell`** (operator): adds 502 `payment_provider_error`. A pending reservation gives 409 `no_active_reservation`. The same applies to `release`.
- **`POST /stripe/webhook`** (unauthenticated; the Stripe signature is the trust boundary): 400 `{"detail":"invalid_signature"}`; 200 `{"received":true}`. The handler looks up reservations by the stored session id. Metadata is informational only, never trusted on its own.
- **`DealOut.reservation`:** `{status: "pending"|"active", expires_at, is_mine, reserved_by}`. `reserved_by` is still operator-only.
- **Settings:** `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. They are never logged, never returned by the API, and never committed. `.env` is already gitignored and `.env.example` is allowed.

## Testing

- **Backend:** `docker compose exec backend pytest`, run once after all steps. Focused files while iterating.
- **Stripe API:** no test calls Stripe. A fixture monkeypatches the `app.payments` functions with a recording fake that can be set to raise `PaymentError`. Webhook tests sign with a fixed test secret set through `settings`.
- **Migration:** `alembic downgrade 0007`, then `upgrade head`, on `deal_test`; `alembic check` on both databases.
- **Frontend:** `npm run build`. Chrome checks as listed in Step 5. Live Stripe test mode only with keys and `stripe listen` that the user provides.

## Notes for the AI

- Only use Stripe test-mode keys that the user puts in `.env`. Never type, print or commit keys. Card entry on Stripe's hosted page uses only Stripe's published test card numbers, in test mode.
- Keep all Stripe imports in `app/payments.py`, so tests monkeypatch one seam.
- Holding the deal row lock across the Checkout Session call is acceptable at this scale. Commit only after Stripe returns a session.
- The investor's partial unique index now includes pending, so an investor paying for one deal can't start another. That is `already_reserving`, as intended.
- Abandoned reservations don't count for the cooldown, because an unfinished payment isn't a held reservation.
- Lazy expiry stays the model. `release_deposits` is a bounded sweep, not a worker.
- Verify the exact Stripe SDK calls and the Checkout Session `payment_status` and PaymentIntent status for manual capture against the pinned SDK at implement time. The contract above relies on the PaymentIntent status `requires_capture`, not on the session's `payment_status`.
- Restore dev data after browser checks: void or cancel any test PaymentIntents and reservations created, and keep the deals as they were.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":25144,"specSha256":"06dafebc5d9b766f8d1ad4b6fe1ce1a2e92d259fc8574a16b0de74cf35960567","branch":"refs/heads/feature/stripe-deposit","head":"04aa2df56aecfc7b50a7943e48037ba4277c2f60","baseRef":"refs/heads/main","baseCommit":"9bf48a2d71e6703087ff01366ff1f58fa8f7f2ec","sourceTree":"dcbfa11e283f98784866b2cd8d5bf8e2dafb81db","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** 04aa2df56aecfc7b50a7943e48037ba4277c2f60
**Base commit:** 9bf48a2d71e6703087ff01366ff1f58fa8f7f2ec
**Base ref:** main
**Spec hash:** 06dafebc5d9b766f8d1ad4b6fe1ce1a2e92d259fc8574a16b0de74cf35960567
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-07T14:18:30Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-07T14:24:00Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain --untracked-files=all`: pass (HEAD and merge base match the request, spec hash matches, only review.md and findings.md dirty)
- `docker compose exec -T backend pytest -q`: pass (248 passed)
- `docker compose exec -T backend alembic check`: pass (no new upgrade operations)
- `docker compose exec -T -e DATABASE_URL=...deal_test backend sh -c "alembic downgrade 0007 && alembic upgrade head && alembic check"`: pass
- `docker compose exec -T frontend npm run build`: pass
- In-container probe of the pinned stripe 17.1.0 SDK against a closed local port (no Stripe call): pass (`HTTPXClient` failures surface as `APIConnectionError`; `expire_async` and `capture_async` exist)

### Evidence

- Reviewed the complete `9bf48a2..04aa2df` delta (25 files): migration 0008, models, config, compose, `.env.example`, `app/payments.py`, `app/reservations.py`, reservations, deals and new stripe_webhook routers, schemas, ReservationPanel.vue, useDeals.ts, docs and plan, and all new and changed backend tests.
- Webhook trust boundary: `verify_event` rejects a missing secret or signature, verifies the raw body with a 300-second tolerance, and the handler looks reservations up only by the stored session id. Tests cover bad, missing, wrong-secret and stale signatures.
- Stripe is imported only in `app/payments.py`. Secrets come from settings and are not logged or returned. No test calls Stripe (FakePayments fixture and a fake client in test_payments.py).
- Money paths: reserve rolls back on a checkout failure, sell captures under the row lock and rolls back with 502, late payments are voided, and the void sweep retries. F-22 and F-23 repairs were re-examined in backend/app/payments.py:126-154 and backend/app/reservations.py:111-141, and both are closed.
- Frontend: return-flow polling, pending, active and operator states, and the new error messages match spec Step 5. Live Stripe and Chrome checks were not part of this review.

### Findings

- F-22 [P2] closed (capture retry after an ambiguous failure, verified)
- F-23 [P2] closed (per-row sweep, verified)
- F-24 [P3] open: permanently unvoidable holds are retried on every deal read, and 20 of them still starve the sweep
- F-25 [P3] open: downgrading 0008 leaves deals with a pending reservation stuck in reserved
- Carried forward unchanged: F-02 (unverified), F-04, F-05, F-12, F-13 (unverified), F-17, F-18, F-19. None is P0 or P1.

### Remaining risk

- Live Stripe test mode (real Checkout, webhook delivery through `stripe listen`, capture and void) was not exercised: no keys are configured, and no real Stripe call was made.
- No browser (Chrome) check of ReservationPanel in this review. No lint, typecheck or frontend unit test command is configured.
- The 0008 downgrade was round-tripped only on the empty `deal_test` database, not with pending or abandoned rows present (see F-25).
- Race between a webhook activation and the investor's pending cancel can turn a "Stop reserving" into a cancel with a cooldown. Unverified edge case, not recorded as a finding.

## Findings

### 8/F-22 [P2] closed - Capture is not safe to retry after an ambiguous Stripe failure

**File:** backend/app/payments.py:122
**Found:** 2026-12-07 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `capture` turns every `StripeError` into `PaymentError`. That includes a timeout or connection error after Stripe has already captured the charge: the client uses a 10-second timeout, `max_network_retries=0` and no idempotency key. `sell` then rolls back and returns 502, leaving the reservation `active` with `deposit_status=held`. Every later "Mark sold" calls capture again, and Stripe refuses it because the intent is already `succeeded`. The result is a 502 every time, so the deal cannot be sold in the app. When the reservation later ends, the void sweep cannot cancel a succeeded intent either. `void` only tolerates `canceled`, so the row stays `held` forever, and the investor has been charged £1,000 on a deal the app shows as available again. `void` already handles the matching already-cancelled case, but `capture` does not. The trigger is a timeout after a server-side success, so this was not reproduced. Real money is at risk only once live keys exist; today the feature is test mode only.
**Suggested fix:** In `capture`, on `StripeError` check `payment_intent_status(pi)`. Treat `succeeded` as success, and raise `PaymentError` only for any other status. Optionally pass an idempotency key, such as `capture-<pi>`, on the capture call. Add one test with the fake raising on capture while the intent reports `succeeded`. No current requirement is lost.
**Resolution:** Fixed in Step 7 (2026-12-07): on a Stripe error, `capture` (backend/app/payments.py) now checks the payment intent and treats `succeeded` as captured, so a capture whose response was lost, or a retried Mark sold, succeeds instead of returning 502 forever. Any other status still raises (`PaymentUnavailable` for a connection error). No idempotency key, because Stripe replays a stored result for 24 hours, which could repeat a transient failure. Tests in backend/tests/test_payments.py cover both. Awaiting `/audit` to close. Closed 2026-12-07 by independent review of 9bf48a2..04aa2df: `capture` (backend/app/payments.py:142-154) now retrieves the intent on any `StripeError` and returns on `succeeded`, re-raising the original error otherwise (connection errors as `PaymentUnavailable`, and also when the status check itself fails). `sell` (backend/app/reservations.py:298-310) keeps the row `held` and returns 502 only when capture really failed, so a retried Mark sold succeeds. The matching ended-reservation case is covered by `void` raising `DepositCaptured`. Verified the pinned stripe 17.1.0 raises `APIConnectionError` for an unreachable host through `HTTPXClient`; backend/tests/test_payments.py passes (248 passed overall). No new defect introduced.

### 8/F-23 [P2] closed - One permanently failing void stops the deposit sweep for every other hold

**File:** backend/app/reservations.py:129
**Found:** 2026-12-07 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** `release_deposits` orders held deposits by `ended_at` and `break`s on the first `PaymentError`, assuming Stripe is unreachable. Some voids fail permanently:
- an intent that was already captured (see F-22)
- an intent from another Stripe account after the test keys change (`resource_missing`)
- any other non-cancelable intent

Such a row stays oldest and first in the batch, so every later sweep stops on it. No other investor's £1,000 hold is ever voided by the app, and those holds fall back to Stripe's 7-day auto-release. The spec asks for a failed void to stay `held` and be retried; it does not ask for one failure to block the rest. The sweep also runs inside `expire_due` on `GET /deals` and `GET /deals/{id}`, which are reached at backend/app/routers/deals.py:114 and :129. While the poison row exists, every deal browse makes two Stripe round trips (cancel, then retrieve) with a 10-second timeout each, so it can add up to about 20 seconds when Stripe is slow. This was found by reading the code path; the poison states were not reproduced against Stripe.
**Suggested fix:** Replace the `break` with `continue`, so each row is tried independently. If the early exit on outages is still wanted, stop only on `stripe.APIConnectionError` or a timeout, surfaced as a distinct error. Consider ordering by a last-attempt time, or skipping rows whose void failed recently, so one bad row is not retried on every browse. Add a test where the first held row fails and a second row is still released. The only behaviour lost is the "stop at the first failure" shortcut, which no requirement depends on.
**Resolution:** Fixed in Step 7 (2026-12-07): `release_deposits` (backend/app/reservations.py) now tries each held row on its own. A `PaymentError` is logged and the sweep moves on. Only `PaymentUnavailable` (connection error or timeout) stops it. A hold that `void` finds already captured raises `DepositCaptured`; the row is recorded as `captured` with an error log asking for a refund in Stripe, and leaves the retry loop. New tests in backend/tests/api/test_deposit_api.py: an unvoidable first row with the second still released, an unreachable Stripe stopping the sweep, and an already-captured hold leaving the sweep. Awaiting `/audit` to close. Closed 2026-12-07 by independent review of 9bf48a2..04aa2df: `release_deposits` (backend/app/reservations.py:111-141) now `continue`s past a generic `PaymentError`, records `captured` on `DepositCaptured`, and breaks only on `PaymentUnavailable`; `void` (backend/app/payments.py:126-139) maps connection errors to `PaymentUnavailable` without a status check. One bad row no longer blocks the rest, and the three sweep tests in backend/tests/api/test_deposit_api.py pass. The residual cost of retrying permanently unvoidable rows on every browse, and starvation once 20 such rows exist, is tracked separately as F-24.

## Try it now

Run or do:

1. Copy `.env.example` to `.env` and set `STRIPE_SECRET_KEY` to your Stripe test key (`sk_test_...`).
2. Run `stripe listen --forward-to localhost:8000/stripe/webhook` and put the `whsec_...` it prints in `STRIPE_WEBHOOK_SECRET`.
3. Run `docker compose up -d backend`.
4. Sign in as `inv2@example.com`, open http://localhost:3000/deals/f749916f-8461-45b3-a4b1-037c398ffdea and click Reserve for 72 hours, then Continue to payment.
5. On Stripe's page, pay with the test card `4242 4242 4242 4242` (any future expiry date and any CVC).

Expected:

You return to the deal, which first shows "Payment authorised. Confirming your reservation..." and then "Reserved. You have 72 hours." along with "Your £1,000 deposit is held on your card." In the Stripe test dashboard, the payment shows as uncaptured. If you then sign in as `op@example.com` and click Mark sold, the payment shows as captured. Without keys, Reserve shows "Payments aren't set up yet. Try again later."

This proves:

Reserve places a £1,000 card hold through Stripe Checkout, the webhook turns it into a 72-hour reservation, and Sell captures the deposit.
