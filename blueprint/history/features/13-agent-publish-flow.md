# Feature: Agent publish flow

**From build-plan:** feature 13
**Build attempt:** 1
**Status:** verified
**Branch:** feature/agent-publish-flow

## Goal

The Grok bot agents that publish deals to Trello can push a qualified deal straight into the marketplace. They call one endpoint authenticated with a shared API key in a request header, sending the Trello card data: title, price, property types, outcode, photo URLs, analysis summary and source reference, plus an optional yield. The backend downloads each photo into the existing photo storage and creates the deal as `available`. The operator can still create deals by hand.

## In scope

- **`POST /agent/deals`:** authenticated only by the shared key in the `X-API-Key` header, compared in constant time. No session or cookie is involved.
- **Key configuration:** the key comes from the `AGENT_API_KEY` environment variable. With no key configured, the endpoint refuses every call (503 `agents_not_configured`), so it can never run unauthenticated.
- **Payload:** matches the Trello card. Validation is the same as manual creation, except:
  - Yield is optional and stored empty when absent.
  - `source_reference` is required.
  - Property types may be sent as the existing slugs or as their display names, case-insensitively.
- **Photos:** up to 20 photo URLs, each downloaded into the existing upload storage under the same rules as manual uploads (JPEG, PNG or WebP, detected from the bytes; at most 10 MB each).
  - Downloads use `http`/`https` only and follow no redirects.
  - Only hosts that resolve to public addresses are fetched.
  - Each download has a timeout.
- **All or nothing:** if any photo fails, nothing is created and the response says which URL failed.
- **Duplicates:** an agent push whose `source_reference` matches an earlier agent-pushed deal returns 409 with the existing deal's id, and creates nothing.
- **Yield may be empty:**
  - The deal list and detail show "Yield not provided" instead of a percentage.
  - The min-yield filter excludes those deals.
  - The operator's edit form opens with yield blank and requires it to save, as today.
- **Operator view:** an agent-pushed deal shows "Added by agent" next to its source reference on the deal page.
- **Docs:** `.env.example` and the AGENTS.md Commands section explain `AGENT_API_KEY`. The overview data model is updated.

## Out of scope

- Posting to or reading from Trello.
- Updating or deleting deals through the agent endpoint (create only).
- One key per agent, key rotation, or a key management UI.
- The operator import from scout-api (feature 15) and re-analysis (feature 14).
- Notifying partners or investors about new deals (post-MVP feature 22).
- Rate limiting.

## Build loop

`workflow.stepReview` is `feature`: `/implement` builds every step, then presents one final review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step checkpoint commits; `/complete` makes the single feature commit. This feature adds an authentication boundary for outside callers, a migration and server-side fetching of outside URLs, so independent review (`when-sensitive`) applies, and its checkpoint commit needs your approval.

## Build steps

- [x] **Step 1 - Migration and model.**
  - Migration `0011_agent_deals`:
    - `deals.yield_pct` becomes nullable. The existing range check still applies when it is set.
    - New `deals.origin` enum `deal_origin` (`manual` | `agent`), not null, default `manual`. Existing rows become `manual`.
    - `deals.created_by_id` becomes nullable, with check `origin = 'agent' OR created_by_id IS NOT NULL`.
    - Partial unique index `uq_deals_agent_source_reference` on `source_reference` where `origin = 'agent'`.
    - The downgrade raises with a clear message if any agent deal or any deal with an empty yield exists, instead of deleting or inventing data. Otherwise it reverses every change.
  - Models: `Deal.origin`, optional `created_by_id` and `yield_pct`. `DealOut.yield_pct` becomes `Decimal | None` and `DealOut` gains `origin`. `DealIn` and `DealPatch` keep yield required for manual work.
  - **Done when:** `upgrade head`, `downgrade 0010` and `upgrade head` round-trip on `deal_test`, the downgrade refusal is covered by a test or a recorded run, `alembic check` is clean, and the full backend suite passes.

- [x] **Step 2 - Photo download.**
  - `backend/app/photo_fetch.py`: `async fetch_photo(url) -> tuple[bytes, content_type]`, using the installed `httpx`:
    - Only `http`/`https` URLs, up to 2,000 characters.
    - Before connecting, resolve the host and refuse if any address is not global (loopback, private, link-local, reserved, multicast or unspecified).
    - No redirects followed: a 3xx counts as a failure.
    - A 10-second total timeout.
    - Stream the body and stop past `MAX_PHOTO_BYTES`.
    - Require `detect_image_type` to recognise the bytes.
  - It raises one `PhotoFetchError` with a reason (`invalid_url`, `blocked_host`, `unreachable`, `bad_status`, `too_large`, `unsupported_image`).
  - Tests use an `httpx.MockTransport` and a stubbed resolver as the seam, so no real network is touched.
  - **Done when:** unit tests cover each reason, plus a JPEG, a PNG and a WebP succeeding, and the backend suite passes.

- [x] **Step 3 - Agent endpoint.**
  - Add `agent_api_key: str = ""` to `Settings`. Add `AGENT_API_KEY: ${AGENT_API_KEY:-}` to the backend `environment` in `docker-compose.yml`, next to the Stripe keys.
  - New router `backend/app/routers/agent.py`, mounted in `main.py`. Request and response in Data / contracts.
  - Order:
    1. Check the key (503 or 401).
    2. Validate the payload (422).
    3. Check for an existing agent deal with that `source_reference` (409).
    4. Download every photo in order (422 `photo_failed` on the first failure).
    5. Create the deal with `origin=agent`, `created_by_id=null` and `status=available`, plus its photo rows.
    6. Write the files, commit, and return 201.
  - A race on the same `source_reference` is caught by the unique index and returns 409 too. A commit failure removes any written files, as manual upload does.
  - The key and the full request body are never logged.
  - **Done when:** API tests (with `fetch_photo` faked) cover:
    - Happy path: the deal is stored with `origin=agent`, yield empty or set, slugs and display names normalised, photos stored and served by the existing photo route, and the deal visible to the operator in `GET /deals`.
    - Missing, wrong and unconfigured keys.
    - Each validation error, including too many photos, an unknown property type and a missing `source_reference`.
    - A duplicate, including a concurrent pair.
    - A photo failure leaving no deal, no rows and no files.
    - A session cookie alone being refused.
    - The full backend suite passes.

- [x] **Step 4 - Frontend for empty yield and agent deals.**
  - `composables/useDeals.ts`: `yield_pct: string | null`, plus `origin`.
  - `pages/deals/index.vue` card and `pages/deals/[id]/index.vue` key metrics: show "Yield not provided" (in the muted style, not the primary percentage style) when yield is null.
  - `pages/deals/[id]/index.vue`: for the operator, show "Added by agent" next to the source reference when `origin` is `agent`.
  - `DealForm.vue` already starts yield blank when the initial value is null and requires it; confirm and keep.
  - **Done when:** `npm run build` passes, and in Chrome, after pushing a test deal with no yield through `curl` with a dev-only key:
    - The deal shows in the operator's list with "Yield not provided" and on its page with "Added by agent" and the downloaded photo.
    - Editing it requires a yield.
    - No horizontal scroll at 390px, light and dark contrast at least 4.5:1, and no console errors.
    - The test deal and its photo files are deleted afterwards.

- [x] **Step 5 - Docs and overview.**
  - `.env.example`: an `AGENT_API_KEY=` line with a comment. AGENTS.md Commands: how to set it, and a sample `curl` push.
  - `blueprint/context/project-overview.md`: `Deal.origin`, nullable `created_by_id`, and the agent endpoint and header.
  - **Done when:** the docs read correctly and the overview's source hash still matches the plans.

- [x] **Step 6 - Repair F-28 (P1): bind the photo download to the checked address.**
  - `photo_fetch.py` connects to the resolved, validated IP, keeps the original `Host` header and sets TLS `sni_hostname`, so httpx never looks the name up again. The DNS lookup now runs inside the 10-second timeout.
  - **Done when:** `tests/test_photo_fetch.py` proves the request goes to the checked IP (IPv4, IPv6, explicit port) with the original Host and SNI, and that a slow lookup fails as `unreachable`. A live HTTPS download still works, and wrong-host and expired certificates are still refused.

- [x] **Step 7 - Repair F-30 (P3): release the database connection before downloads.**
  - `agent.py` ends the duplicate pre-check's read transaction before fetching photos. The unique index still catches races at flush.
  - **Done when:** an API test shows no "idle in transaction" connection during a download, and fails without the fix.

- [x] **Step 8 - Repair F-29 (P3): duplicate agent reference on operator edit.**
  - `update_deal` answers a violation of `uq_deals_agent_source_reference` with a 422 field error on `source_reference` (type `duplicate_source_reference`); other integrity errors still raise. `dealFieldErrors` shows "Another agent deal already uses this source reference."
  - **Done when:** an API test shows the 422 and the unchanged deal; `npm run build` passes.

## Files / areas

- **Backend:**
  - `backend/alembic/versions/0011_agent_deals.py` (new), `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/config.py`
  - `backend/app/photo_fetch.py` (new), `backend/app/routers/agent.py` (new), `backend/app/main.py`, `backend/app/deals.py` (reuse the photo helpers)
  - Tests: `backend/tests/test_photo_fetch.py` (new), `backend/tests/api/test_agent_api.py` (new)
- **Frontend:** `frontend/app/composables/useDeals.ts`, `frontend/app/pages/deals/index.vue`, `frontend/app/pages/deals/[id]/index.vue`, `frontend/app/components/DealForm.vue` (check only)
- **Config and docs:** `docker-compose.yml`, `.env.example`, `AGENTS.md`, `blueprint/context/project-overview.md`

## Data / contracts

**Request:** `POST /agent/deals`, header `X-API-Key: <key>`, JSON body (unknown fields rejected):

| Field | Type | Rules |
| --- | --- | --- |
| `title` | string | as manual: trimmed, 1-200 characters |
| `price_pence` | integer | at least 1 |
| `yield_pct` | decimal or null | optional; 0-100 with up to 2 decimal places when given |
| `property_types` | list of strings | at least one; each an existing slug or display name (case-insensitive), normalised to slugs, duplicates removed |
| `outcode` | string | as manual (normalised and checked) |
| `analysis_summary` | string | optional, up to 10,000 characters, default "" |
| `source_reference` | string | required, trimmed, 1-100 characters |
| `photo_urls` | list of strings | optional, at most 20, each up to 2,000 characters |

**Responses:**

| Status | Body | When |
| --- | --- | --- |
| 201 | `{deal_id, url}` where `url` is `<frontend base>/deals/<id>` | created |
| 401 | `{detail: "invalid_api_key"}` | header missing or wrong |
| 503 | `{detail: "agents_not_configured"}` | no `AGENT_API_KEY` set |
| 409 | `{detail: "duplicate_source_reference", deal_id}` | an agent deal already has this `source_reference` |
| 422 | `{detail: "photo_failed", index, url, reason}` | a photo couldn't be downloaded; `reason` is one of the `PhotoFetchError` reasons |
| 422 | FastAPI validation errors | invalid payload |

**Display names to slugs:** "Consented Sites" → `consented-sites`, "Permitted Development" → `permitted-development`, "Short Leases" → `short-leases`, "Residential Blocks" → `residential-blocks`.

**Deal rows:** agent deals have `origin = agent`, `created_by_id = null`, `status = available`, and `yield_pct` null when not sent. Photos follow the existing `deal_photos` and file layout.

**Rendering:** agent-supplied text (title, summary, reference) renders only through text interpolation, as manual deals already do.

## Testing

- **Backend:** `docker compose exec backend pytest` (full), plus focused runs of `tests/test_photo_fetch.py` and `tests/api/test_agent_api.py`. No real network: fake `fetch_photo` in the API tests, and use `httpx.MockTransport` with a stubbed resolver in the fetch tests. Point the upload directory at a temporary path, as the existing photo tests do.
- **Migration:** round trip on `deal_test` only, plus `alembic check`.
- **Frontend:** `npm run build`. There is no unit runner. Chrome checks against the running dev stack, with a test deal pushed by `curl` using a dev-only key in `.env`, then deleted.

## Notes for the AI

- The shared key is a secret: read it from settings, compare it with `hmac.compare_digest`, and never log it or echo it. Never commit a real key; `.env` is gitignored.
- Treat photo URLs as untrusted even though the agents are trusted: a leaked key must not turn the backend into a proxy into the Docker network or the host.
- Reuse the photo constants and helpers in `app/deals.py` (`MAX_PHOTO_BYTES`, `MAX_PHOTOS_PER_DEAL`, `detect_image_type`, `IMAGE_EXTENSIONS`, `photo_path`) rather than copying them.
- Keep the manual create, edit and upload paths and their tests unchanged, apart from yield becoming optional on output.

## Open questions

The spec uses these defaults; confirm or change them at review, before `/implement`:

1. **Header name:** `X-API-Key`. The agents will need it configured.
2. **Property types:** both slugs and display names are accepted, since the Trello labels are probably the display names.
3. **Duplicate pushes:** a repeated `source_reference` returns 409 with the existing `deal_id` (a bot can treat that as "already published"), rather than updating the deal.
4. **A failed photo** rejects the whole push, rather than creating the deal without that photo.
5. **"Added by agent"** is shown to the operator on the deal page.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":14157,"specSha256":"f4993d47e0ee1677e4c1f4ccbdb443400fc3f2677978c767df3338ddcdfbeea7","branch":"refs/heads/feature/agent-publish-flow","head":"cf844f06a5a763ff5746907f33f33a66dc2e9970","baseRef":"refs/heads/main","baseCommit":"db153500eee850c7abd9160b4bcb40b74622e504","sourceTree":"baee56889a317e76f8aae74ad23afb7eaa6073fc","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** cf844f06a5a763ff5746907f33f33a66dc2e9970
**Base commit:** db153500eee850c7abd9160b4bcb40b74622e504
**Base ref:** main
**Spec hash:** f4993d47e0ee1677e4c1f4ccbdb443400fc3f2677978c767df3338ddcdfbeea7
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-12-09T02:51:48Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-12-09T02:55:18Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `db153500eee850c7abd9160b4bcb40b74622e504..cf844f06a5a763ff5746907f33f33a66dc2e9970` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

Fresh-context declaration: this review ran in an isolated subagent that was started without the builder conversation. It worked only from the project-local Audit skill, `reference/independent-review.md`, the active spec and the `db15350..cf844f0` delta. Preflight matched: HEAD is the target, the merge base with `main` is the base, the spec hash matches, and only `review.md` and `findings.md` differ. This is a declaration, not cryptographic proof.

### Commands

- `docker compose exec -T backend pytest -q`: pass (355 passed)
- `docker compose exec -T backend alembic current` and `alembic check` (dev DB, read-only): pass (0011 head, no drift)
- Mutation runs on a copy in the container's `/tmp`, running `pytest tests/test_photo_fetch.py` and `tests/api/test_agent_api.py`: as expected. The tests fail when the URL reverts to the hostname, when the Host header or SNI is dropped, when the lookup moves outside the timeout, when the F-30 rollback is removed, and when the F-29 handler is removed. They do not catch `verify=False`.
- Loopback TLS probe in the container's `/tmp` (throwaway CA, local server on 127.0.0.1, resolver and public check stubbed, `SSL_CERT_FILE` pointed at the CA): pass. A certificate for the hostname was accepted; certificates for a wrong host and for an IP-only SAN were refused (`unreachable`).
- Throwaway API probe in the container's `/tmp` for a yield-less agent deal (list, detail, `min_yield`, partner list, title-only PATCH): pass, behaviour correct
- `npm run build`: not run (it writes build output into the checkout; see remaining risk)
- All container `/tmp` files were removed afterwards.

### Evidence

- backend/app/photo_fetch.py:52-69: the lookup and public check run inside the 10-second timeout. The request goes to `addresses[0]`, with the original `Host` header and `sni_hostname`. httpcore 1.0.9 uses `sni_hostname` as the TLS `server_hostname`.
- test_photo_fetch.py:102-138 asserts the connected URL (IPv4, explicit port, bracketed IPv6), the Host header and SNI, and that a slow lookup is `unreachable`.
- In Python 3.12.16, `ipaddress.is_global` is False for `::ffff:127.0.0.1`, `fc00::1`, `fe80::1`, `100.64.0.1` and `::`.
- backend/app/routers/agent.py:29-34: key check with `hmac.compare_digest`, 503 when unset. :65 rolls back before downloads. :98-109 flushes before writing files, and removes the files on rollback.
- backend/app/routers/deals.py:167-177: the F-29 handler re-raises any other integrity error.
- Migration 0011 matches the model (`alembic check` clean). The downgrade refuses when agent or yield-less deals exist.
- Frontend: null yield renders "Yield not provided" in muted style. "Added by agent" appears for operators only. Agent text is rendered only through interpolation.

### Findings

- F-28 [P1] closed: the repair holds, and TLS still verifies the hostname
- F-29 [P3] closed: the repair holds
- F-30 [P3] closed: the repair holds (in-memory photo buffering stays, as documented)
- F-31 [P3] open (new): no test covers a yield-less deal through the deal API or the min-yield filter

### Remaining risk

- `npm run build` was not run in this review. The frontend has no typecheck or unit runner, so the frontend changes were reviewed only by reading. No Chrome or browser check was done (Check not required).
- The unit tests use MockTransport, so they would not catch TLS verification being turned off (`verify=False`). Verification was confirmed only by the loopback probe in this review.
- `fetch_photo` connects only to the first resolved address, with no fallback to other addresses. A dual-stack host whose first answer is unreachable now fails as `unreachable` (unverified; no real network was used).
- Python 3.12 treats IPv4-compatible `::a.b.c.d` and NAT64 `64:ff9b::/96` addresses as global. They are only reachable through an IPv6 tunnel or NAT64 gateway, which the default Compose network lacks.
- A lookup cut off by the timeout keeps its `getaddrinfo` executor thread running. Slow, attacker-controlled DNS could tie up the default executor for key holders (unverified; callers are trusted and rate limiting is out of scope).
- Photos are still buffered in memory until commit (up to 20 x 10 MB per push).
- No live internet HTTPS download was attempted (no network use without approval).

## Findings

### 13/F-28 [P1] closed - Photo fetch checks one DNS answer but connects with another, so DNS rebinding reaches internal hosts

**File:** backend/app/photo_fetch.py:52
**Found:** 2026-12-09 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The spec's Notes say "a leaked key must not turn the backend into a proxy into the Docker network or the host". `fetch_photo` resolves the host through `_resolve` (:52) and checks every address. But it then passes the hostname URL to `httpx.AsyncClient.stream` (:60-63), and httpx does its own, separate DNS lookup when it connects. The check is not bound to the address that is actually used. A caller with the key and a rebinding DNS name (public address on the first answer, `127.0.0.1` or a Compose service address on the second) passes the check and then connects internally. Reproduced in the backend container: with `_resolve` answering a public address for `localhost`, `fetch_photo("http://localhost:8000/health")` reached the backend's own loopback `/health` and failed only at `unsupported_image`, not `blocked_host`. Different reasons (`unreachable`, `bad_status`, `unsupported_image`) then work as a probe of internal hosts and ports, and any internal URL that serves an image is stored and served as a deal photo.
**Suggested fix:** Connect to the address that was checked. For example, pick one validated address, request `http(s)://<that IP>:<port><path>` with the original `Host` header, and set `extensions={"sni_hostname": host}` so TLS still verifies against the hostname. Or use a small custom transport whose connect step uses only the checked addresses. Add a test where the resolver seam answers a public address while the transport records the connected host. No current requirement is lost.
**Resolution:** Fixed in feature 13 Step 6: `fetch_photo` connects to the checked IP with the original Host header and TLS `sni_hostname`, and the lookup runs inside the timeout. Tests: `test_connects_to_the_checked_address_not_the_hostname`, `test_slow_lookup_is_unreachable`. Live HTTPS download verified; wrong-host and expired certificates still refused. Re-examined 2026-12-09 by independent review of db15350..cf844f0: closed. backend/app/photo_fetch.py:63 builds the request URL from the validated `addresses[0]` (zone stripped), :64 sets `sni_hostname` for https, :69 keeps the original `Host`, and :52-58 run the lookup and check inside the 10-second `asyncio.timeout`. httpx is never given the hostname, so no second lookup happens. IPv6 is bracketed correctly (`https://[2606:2800:220:1::1]/a.jpg`). httpcore 1.0.9 passes `sni_hostname` as `server_hostname` to `start_tls` with httpx's default verifying context, and a loopback run in the container with a throwaway CA confirmed it: a certificate for `photos.example.com` succeeded, while certificates for `wrong.example` and for IP SAN `127.0.0.1` both failed as `unreachable`. Mutation runs in a container `/tmp` copy showed the new tests fail when the URL reverts to the hostname, when the Host header or SNI is dropped, and when the lookup moves outside the timeout. They do not catch `verify=False`, because MockTransport does no TLS (noted under remaining risk). No new defect.

### 13/F-29 [P3] closed - Editing an agent deal's source reference to another agent deal's reference returns 500

**File:** backend/app/routers/deals.py:166
**Found:** 2026-12-09 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The new partial unique index `uq_deals_agent_source_reference` also applies to operator edits. `update_deal` sets `source_reference` from the PATCH and commits with no `IntegrityError` handling. Reproduced on `deal_test` from a test file in the container's `/tmp` (no repo file was changed): two agent deals with references `A` and `B`, then an operator PATCH setting B's reference to `A`, raised an unhandled `IntegrityError` (a 500 in the running app). The transaction rolls back, so there is no data loss. It is operator-only and unlikely, so this is P3. But the spec says the manual edit path stays unchanged, and its form has no field error for this case.
**Suggested fix:** Catch `IntegrityError` on the `update_deal` commit and return a 409 or 422 with a `source_reference` detail that `DealForm` can show. Alternatively, accept the 500 as a known edge case. No current requirement is lost.
**Resolution:** Fixed in feature 13 Step 8: `update_deal` returns a 422 field error (`duplicate_source_reference`) for the agent reference index and the form shows a matching message. Test: `test_operator_edit_to_another_agent_reference_is_field_error`. Re-examined 2026-12-09 by independent review of db15350..cf844f0: closed. backend/app/routers/deals.py:167-177 rolls back, re-raises any other `IntegrityError`, and answers the agent index violation with a 422 on `source_reference`. `dealFieldErrors` (frontend/app/composables/useDeals.ts:162) maps the type to the message, and DealForm.vue:90 shows `errors.source_reference`. With the handler removed in a container `/tmp` copy, the test fails. No new defect.

### 13/F-30 [P3] closed - An agent push holds a database transaction and up to 200 MB of photos while it downloads

**File:** backend/app/routers/agent.py:61
**Found:** 2026-12-09 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** The duplicate pre-check (:61) autobegins a transaction on the request session. The connection then stays checked out, "idle in transaction", through up to 20 sequential downloads (:69). Each download is capped at 10 seconds, plus a DNS lookup that has no timeout, so this can last more than 200 seconds. The default async pool has 5 connections plus 10 overflow. A burst of slow pushes therefore takes connections away from every other route. All downloaded photos are also held in memory until commit (up to 20 x 10 MB). Callers are trusted key holders and rate limiting is out of scope, so this is P3. Found by reading; not load-tested.
**Suggested fix:** End the read transaction after the pre-check (`await db.rollback()` or `commit()`), before downloading, so no connection is held during the fetches. The unique index still catches races at flush. Optionally, write each photo to a temporary path as it downloads instead of buffering them all. No current requirement is lost.
**Resolution:** Fixed in feature 13 Step 7: the pre-check transaction is rolled back before downloads. Test: `test_pre_check_transaction_is_closed_before_downloads` (fails without the fix). Photos are still buffered in memory until commit (up to 20 x 10 MB); not changed. Re-examined 2026-12-09 by independent review of db15350..cf844f0: closed. backend/app/routers/agent.py:65 rolls back after the duplicate pre-check, so no transaction is held during downloads. The flush at :99 opens a new one, and the unique index still catches races (`test_concurrent_duplicates_create_one_deal` passes). With the rollback removed in a container `/tmp` copy, `test_pre_check_transaction_is_closed_before_downloads` fails. The in-memory buffering was the optional part of the suggested fix and stays a known limit. No new defect.

## Try it now

Run or do:

1. Set `AGENT_API_KEY` in `.env` and run `docker compose up -d backend`.
2. Push a deal with no yield:
   ```sh
   set -a; . ./.env; set +a
   curl -X POST localhost:8000/agent/deals -H "X-API-Key: $AGENT_API_KEY" -H 'content-type: application/json' \
     -d '{"title":"Try-it agent deal","price_pence":30000000,"property_types":["Short Leases"],"outcode":"M4","analysis_summary":"Try-it deal.","source_reference":"TRY-1","photo_urls":["https://www.gstatic.com/webp/gallery/1.jpg"]}'
   ```
3. Run the same command again, then once with `-H "X-API-Key: wrong"`.
4. Sign in as `op@example.com`, open the returned `url`, click Edit and save without a yield.
5. On `/deals`, filter by Min yield 0. Delete the deal from its page afterwards.

Expected:

Step 2 answers 201 with `deal_id` and `url`. Step 3 answers 409 `duplicate_source_reference` with the same id, then 401 `invalid_api_key`. In step 4 the page shows the downloaded photo, "Ref TRY-1 · Added by agent" and "Yield not provided", and saving without a yield shows the yield error. In step 5 the deal is not listed.

This proves:

Agents can push deals in with the shared key, their photos are stored by the app, repeats are refused, and yield-less deals display and filter correctly.
