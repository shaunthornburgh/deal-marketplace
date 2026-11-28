# Fix: Add database-backed API tests

**Type:** Fix
**Status:** verified
**Branch:** `fix/add-database-backed-api-tests`

## The problem

pytest only covers pure functions. The rules that carry real risk live in endpoint and transaction code:

- reservation lifecycle and lazy expiry
- the race guarantees (one winner per deal and per investor, reserve versus delete)
- partner/investor visibility
- `source_reference` and `reserved_by` redaction
- the access-request conflict fix

These were proven only by hand with curl and psql. Three independent reviews flagged it as remaining risk, and two real bugs in this area (F-10, F-14) reached review before anyone caught them. Feature 6 (Stripe deposit) builds payments on top of reservations, so a regression there should fail `docker compose exec backend pytest`, not wait for a reviewer.

## The fix

Add an in-process API test harness that runs against a real, separate Postgres database. Then cover the established contracts with focused tests.

- **Dependencies:** pin `httpx==0.29.0` (for `httpx.AsyncClient` + `ASGITransport`) and `pytest-asyncio==1.5.0` in `backend/requirements.txt`. These are test-only, but the image installs one requirements file, as it already does for `pytest`.
- **Test database:** `deal_test`, on the same Compose Postgres, derived from `DATABASE_URL` by swapping the database name.
  - `tests/conftest.py` sets `DATABASE_URL` to the test URL before any `app` import, so `app.db.engine` and Alembic point at `deal_test`.
  - A session fixture creates the database if it is missing (the `deal` role has `CREATEDB`) and runs `alembic upgrade head` programmatically.
  - It never touches the dev `deal` database.
- **Isolation:** an autouse fixture used only by DB tests runs `TRUNCATE … RESTART IDENTITY CASCADE` on every application table before each test. Pure unit tests keep running without touching the database: DB fixtures are opt-in through the `client` and `db` fixtures.
- **Event loop:** `asyncio_mode = auto` with session-scoped fixture and test loops (`asyncio_default_fixture_loop_scope = session`, `asyncio_default_test_loop_scope = session` in `pytest.ini`). The app's single pooled engine then stays on one loop.
- **Helpers in `tests/factories.py`:**
  - `make_user(db, role, …)` and `make_deal(db, …)`
  - `attribute(db, investor, partner)` and `set_criteria(db, partner, …)`
  - `login(client, user) -> AsyncClient`, which inserts a `Session` row with a known token and returns a client carrying the `session` cookie. Magic links and email are bypassed; feature 1 already covers those by hand.
- **Coverage:** reservations, races, visibility, redaction and the F-10 regression (Build steps).
- **Mutation check:** temporarily revert each of the F-14 and F-10 repairs locally, without committing. Confirm the matching new test fails, then restore the repair.
- **Standards:** `coding-standards.md` Testing gets a carve-out. Database-backed API tests are expected for authorization, state-machine, and concurrency boundaries. UI and other integration surfaces stay exempt. `AGENTS.md` notes the test database.

Must not break:

- The dev database. Every new test runs only against `deal_test`.
- The existing 132 tests.
- The `docker compose exec backend pytest` command.
- The running dev stack (no container restarts are needed beyond installing the two packages).

No production code changes are expected. If a new test exposes a real defect, stop and record it as a finding rather than widening this fix.

## Build steps

- [x] **Step 1 - Harness and smoke test** - Add the two pinned dependencies, the `pytest.ini` asyncio settings, `tests/conftest.py` (test URL override, create database plus migrate once per session, truncation, `db` and `client` fixtures), `tests/factories.py`, and `tests/api/test_smoke.py`. The smoke test checks:
  - `GET /health` returns 200
  - an anonymous `GET /deals` returns 401
  - a logged-in investor's `GET /deals` returns a deal created through the factory

  *Done when:* `docker compose exec backend pytest` passes (all 132 existing tests plus the smoke tests), `deal_test` exists, and the dev `deal` database row counts are unchanged before and after the run.
- [x] **Step 2 - Reservation lifecycle and race tests** - `tests/api/test_reservations_api.py`:
  - reserve returns 201, and the deal is `reserved` with `is_mine` true for the holder
  - `reserved_by` is shown to the operator only, and is `null` for other investors and partners
  - `deal_not_available`, `already_reserving`, and `cooldown` with `retry_after`
  - cancel, then cooldown
  - release starts no cooldown
  - sell is final, and later actions return 409
  - delete returns `deal_locked` while the deal is reserved or sold
  - lazy expiry: backdate `expires_at`, and the next `GET /deals` shows the deal available, the reservation `expired`, and `ended_at = expires_at`
  - 403 for partners and the operator on reserve, and for investors on release and sell

  Races, using `asyncio.gather`:
  - 10 concurrent reserves from two investors on one deal give exactly one 201 and nine 409s
  - one investor reserving three deals at once gives exactly one 201
  - 30 reserve-versus-delete pairs never give a 201 together with a 204, and leave no orphaned reservation

  A deterministic lock-queue variant is also needed. The test holds `SELECT … FOR UPDATE` on the deal, queues reserve and delete behind it in a known order (waiting on `pg_stat_activity` lock waiters), then releases. The in-process random race alone did not reproduce F-14 under mutation.

  *Done when:* pytest passes. Reverting the F-14 lock in `delete_deal` locally makes the deterministic reserve-first case fail with "a reservation was granted and then cascade-deleted". Restore the lock afterwards.
- [x] **Step 3 - Visibility, redaction, and access-request tests** - `tests/api/test_visibility_api.py`:
  - a partner with `[retail]` + `[M]` and their attributed investor list only the matching deal, and get `404 deal_not_found` on a non-matching deal's detail and reserve
  - the operator and an unattributed investor see all deals
  - empty criteria see all deals
  - `source_reference` is `null` for partner and investor responses and present for the operator (F-08)

  `tests/api/test_access_requests_api.py`:
  - 12 consecutive public submissions with fresh emails all return 202 and create 12 rows
  - a duplicate pending email returns 202 with no new row
  - approve and dismiss are owner-only, and approving twice returns 409

  *Done when:* pytest passes. Reverting the F-10 literal predicate in `access_request_insert` locally to a bound parameter makes the 12-submission test fail. Restore the literal afterwards. Update `coding-standards.md` and `AGENTS.md` as described above.

## Verify

- Run `docker compose exec backend pytest`. Everything passes, with the new API tests included in the count.
- Compare `SELECT count(*)` on `users`, `deals` and `reservations` in the dev `deal` database before and after the run. The counts are unchanged.
- Run the two mutation checks (F-14 and F-10) and record their failing output. Both repairs are restored afterwards, and `git diff` shows no production code change.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":7212,"specSha256":"b05ee305e9490093e71da67289df88602ca225684afe2a1180acd7f47dcf3ddb","branch":"refs/heads/fix/add-database-backed-api-tests","head":"d16317409939867129371d2b3f201ec62122d58e","baseRef":"refs/heads/main","baseCommit":"d16317409939867129371d2b3f201ec62122d58e","sourceTree":"3d10024876844e61139e1c3200115bf007780562","landing":"local-merge","absentOptional":[]} -->

## Findings

No ledger findings were resolved by this fix. It adds regression coverage for findings already closed in earlier work: `4/F-08` (source_reference redaction), `3/F-10` (access-request ON CONFLICT predicate), and `5/F-14` (reserve-versus-delete race).

## Verification evidence

- `docker compose exec backend pytest`: 155 passed (132 existing + 23 new API tests).
- Dev database row counts (users, deals, reservations) were 18/5/12 before and after the run; tests ran only against `deal_test`.
- Mutation checks (repairs temporarily reverted locally, then restored with no diff):
  - F-14 lock removed from `delete_deal`: `test_reserve_and_delete_queued_on_a_held_row_lock[reserve]` failed with "a reservation was granted and then cascade-deleted". The timing-based `test_reserve_and_delete_never_both_succeed` did not catch it, which is why the deterministic lock-queue test exists.
  - F-10 predicate switched back to a bound parameter: `test_many_consecutive_submissions_succeed` and three related tests failed.
- `npm run build`: passed (frontend unchanged).
- No production code under `backend/app` or `frontend` changed.
- Independent review: not required (`when-sensitive`; test and documentation change only).

## Try it now

Run or do:

```bash
docker compose exec backend pytest tests/api -q
```

Expected:

```text
.......................                                                  [100%]
23 passed, 1 warning in ~1.5s
```

This proves:

The reservation, visibility, redaction, and access-request rules are now enforced by automated tests against a real Postgres test database, without touching the dev data.
