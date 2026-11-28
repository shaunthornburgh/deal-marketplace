# Fix: Reject oversized photo uploads before parsing

**Type:** Fix
**Status:** verified
**Branch:** `fix/reject-oversized-photo-uploads-before-parsing`
**Fixes:** F-07

## The problem

`POST /deals/{id}/photos` (`backend/app/routers/deals.py`) takes `file: UploadFile`. FastAPI parses the whole multipart body before it resolves dependencies, and Starlette spools large file parts to temporary disk with no size limit. The 10 MB cap in `_read_limited` and the auth checks (401 and 403) therefore only run after the entire body has been received and written.

The independent review saw an anonymous 100 MB POST, and an investor's 100 MB POST, fully uploaded before they were rejected. Any client can make the backend take in and temporarily store bodies of any size.

## The fix

Bound the request body for this one route before FastAPI reads it:

- Add a small pure function `photo_upload_rejection(method, path, headers) -> int | None` in `app/deals.py`. It returns:
  - `None` for any request that is not a `POST` to `/deals/{id}/photos`.
  - `411` when that request has no valid `Content-Length` header (missing, non-numeric, or negative).
  - `413` when `Content-Length` is greater than `MAX_PHOTO_REQUEST_BYTES`, which is `MAX_PHOTO_BYTES` plus 64 KiB of multipart overhead.
  - `None` otherwise.
- Add a pure ASGI middleware `PhotoUploadLimitMiddleware` in `app/upload_limit.py`. It calls the function and, on a rejection, sends a JSON response straight away without reading the body:
  - 413 sends `{"detail": "file_too_large"}`, the existing upload error.
  - 411 sends `{"detail": "length_required"}`.
- Register it in `app/main.py` before CORS. Starlette runs the last-added middleware outermost, so CORS wraps it and early rejections still carry CORS headers for the browser.

Why `Content-Length` is enough:
- uvicorn's HTTP parser enforces `Content-Length` framing, so a client cannot send more bytes than it declared.
- Browsers (`FormData`) and curl `-F` always send `Content-Length`. Requiring it on this one route costs nothing.
- curl sends `Expect: 100-continue` for large bodies, so a 413 goes back before the body is transmitted.

Must not break:
- Uploads of 10 MB or less (exactly 10 MB of file must still return 201).
- The handler's own exact 10 MB check (`_read_limited`), its 413/415/409 responses, auth order, and every other route.
- Non-POST methods on the photo route.

Remaining exposure, accepted: an anonymous caller can still send up to about 10 MB before the 401. The body is now bounded, which is what F-07 asks for. No new dependency is added.

## Build steps

- [x] **Step 1 - Bound photo upload bodies before parsing** - Add `MAX_PHOTO_REQUEST_BYTES` and `photo_upload_rejection` to `app/deals.py`, add `app/upload_limit.py` with `PhotoUploadLimitMiddleware`, register it in `app/main.py`, and add `tests/test_photo_upload_limit.py`. *Done when:*
  - `docker compose exec backend pytest` passes. New tests cover:
    - non-matching paths and methods (`GET` on the photo URL, `POST /deals`, `/deals/{id}/photos/{photo_id}`)
    - a missing, non-numeric, or negative `Content-Length` returns 411
    - exactly the limit returns None, and the limit + 1 returns 413
  - Against the running backend with curl:
    - An anonymous 100 MB upload gets 413 back in under 1 second, with the body not sent. Check the time and `%{size_upload}`.
    - An investor's 100 MB upload gets the same 413.
    - The operator's PNG upload still returns 201, and exactly 10 MB of file still returns 201.
    - 10 MB + 1 byte of file still returns 413 from the handler.
    - An anonymous small upload still returns 401.
    - `GET /deals` is unaffected.

## Verify

- Run `docker compose exec backend pytest`.
- Run the curl checks above, using the timing and upload size reported by `curl -w '%{http_code} %{time_total} %{size_upload}'`.
- In the browser, upload a photo on `/deals/[id]/edit` to confirm normal uploads still work.
- The frontend is unchanged, so `npm run build` is only a regression check.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4027,"specSha256":"3bd68fb4a158dab71de1097ac2efd2d3fc6c36dd105d73edfa4a2984d643b8f4","branch":"refs/heads/fix/reject-oversized-photo-uploads-before-parsing","head":"8e28ab1a7fe284869b5118233626cdb3fb78a60c","baseRef":"refs/heads/main","baseCommit":"d04f831ba201cecab64b7ec4bd385796e45fe38a","sourceTree":"fa3ce4a4d4d824219837469cbf455cb9d764e582","landing":"local-merge","absentOptional":[]} -->

## Findings

### reject-oversized-photo-uploads-before-parsing/F-07 [P2] closed - Photo upload bodies of any size are received and spooled before auth and the 10 MB cap run

**File:** backend/app/routers/deals.py:175
**Found:** 2026-11-28 by /audit independent (scope: current; lens: security, performance)
**Why it matters:** `upload_photo` takes `file: UploadFile`. FastAPI 0.115 parses the whole multipart body (`request.form()`) before it resolves dependencies, and Starlette spools file parts over 1 MB to temporary disk with no size limit. `_read_limited` only enforces 10 MB after the full body has been received and written. Observed locally: an anonymous 100 MB POST to `/deals/{id}/photos` was fully uploaded before the 401, and an investor's 100 MB POST was fully uploaded before the 403. So any client, signed in or not, can make the backend take in and temporarily write arbitrarily large bodies. The spec's intent ("Read at most 10 MB + 1 byte", "don't trust the Content-Length header alone") holds only inside the handler. P2 because the temp files are cleaned up after each request and the stack is local-only today.
**Suggested fix:** Reject oversized bodies before multipart parsing. The smallest fix in this repo is a tiny ASGI middleware (or a dependency-free check in a wrapper route that takes `Request`, authenticates first, then streams `request.stream()` with a running byte cap) that returns 413 when `Content-Length` exceeds about 10 MB plus multipart overhead and stops reading a chunked body once it passes the cap. Alternatively, set a body-size limit at the reverse proxy when one is added, and record that decision. No current requirement is lost.
**Resolution:** Fixed by fix `reject-oversized-photo-uploads-before-parsing`. `PhotoUploadLimitMiddleware` (`backend/app/upload_limit.py`), driven by `photo_upload_rejection` in `app/deals.py`, rejects `POST /deals/{id}/photos` before the body is read: 413 when `Content-Length` exceeds 10 MB + 64 KiB, 411 when the length is missing or invalid. Checked with curl: anonymous, investor, and operator 100 MB uploads got 413 in about 1 ms with 0 bytes sent; exactly 10 MB still got 201; 10 MB + 1 still got 413 from the handler; a small anonymous upload got 401; a chunked upload with no length got 411; the 413 carries the CORS header. pytest: 48 passed. A browser upload on the edit page still works.
Closed 2026-11-28 by independent review (fresh subagent, claude-opus-5-5) of d04f831..8e28ab1. Re-examined `backend/app/deals.py:47-83`, `backend/app/upload_limit.py`, `backend/app/main.py:10-11` and the unchanged handler (`routers/deals.py:155-185`). Reproduced: anonymous and investor 100 MB uploads got 413 in about 3 ms with 0 bytes sent; with `Expect:` disabled the server closed after about 2.3 MB, so nothing is spooled; a chunked upload got 411; trailing-slash and `%70hotos`-encoded paths were still caught (413); CORS headers are on the 413; small anonymous upload got 401; operator small and exactly 10 MB uploads got 201 (test photos deleted afterwards); 10 MB + 1 got 413 from the handler; `GET /deals` 200; GET on the photo route still 405. Duplicate, conflicting (CL + TE), signed, and non-ASCII-digit `Content-Length` headers are rejected by uvicorn/httptools with 400 before the middleware runs, so the `isdigit`/`int` path cannot be reached with those inputs. No new defect found.

## Independent review

**Status:** passed
**Target commit:** 8e28ab1a7fe284869b5118233626cdb3fb78a60c
**Base commit:** d04f831ba201cecab64b7ec4bd385796e45fe38a
**Base ref:** main
**Spec hash:** 3bd68fb4a158dab71de1097ac2efd2d3fc6c36dd105d73edfa4a2984d643b8f4
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2026-11-28T00:38:45Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2026-11-28T00:40:30Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `d04f831ba201cecab64b7ec4bd385796e45fe38a..8e28ab1a7fe284869b5118233626cdb3fb78a60c` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD` / `git merge-base main HEAD` / `shasum -a 256 blueprint/context/current-feature.md` / `git status --porcelain --untracked-files=all`: pass (target, base, and spec hash match; only review.md and findings.md differ)
- `docker compose exec backend pytest`: pass (48 passed)
- curl checks against the running backend (anonymous, investor, operator; 100 MB, exactly 10 MB, 10 MB + 1, small, chunked, no-Expect, trailing slash, encoded path, CORS origin, `GET /deals`, GET on the photo route): pass
- raw-socket `Content-Length` edge cases (duplicate, CL + TE, signed, non-ASCII digit, padded): pass (uvicorn returns 400 before the middleware)

### Evidence

- Delta reviewed: `backend/app/deals.py`, `backend/app/main.py`, `backend/app/upload_limit.py`, `backend/tests/test_photo_upload_limit.py`, `blueprint/context/current-feature.md`, plus the unchanged handler `backend/app/routers/deals.py:155-185`.
- Anonymous and investor 100 MB uploads: 413 `file_too_large` in about 3 ms, `size_upload=0`. With `Expect:` disabled, the connection closed after about 2.3 MB.
- Chunked upload with no length: 411 `length_required`. `/photos/` and `%70hotos` paths: 413. Uppercase path: 404 (not routed).
- 413 carries `access-control-allow-origin: http://localhost:3000` and `allow-credentials: true` (CORS is outermost).
- Operator small PNG and exactly 10 MB: 201; 10 MB + 1: 413 from the handler; anonymous small: 401; `GET /deals`: 200; GET on the photo route: 405. The two test photos were deleted afterwards (204).
- Middleware order matches Starlette's add_middleware semantics (last added is outermost).

### Findings

- F-07 closed (repair holds, no new defect)
- No new findings

### Remaining risk

- Browser upload on `/deals/[id]/edit` and the frontend `npm run build` regression check were not re-run in this review (frontend unchanged in the delta).
- The middleware and its registration order have no automated test; it is covered only by the curl evidence above, which follows the coding standards' rule for integration surfaces.
- Outside this delta: other body-bearing routes (JSON endpoints) still read the full request body before auth with no size cap. Not tested here; it is not part of F-07.
- No lint, format, or typecheck command is configured, so those signals were unavailable.

## Try it now

Run or do:

```bash
head -c 104857600 /dev/zero > /tmp/huge.bin
curl -s -w ' %{http_code} sent=%{size_upload}B\n' -F "file=@/tmp/huge.bin" \
  http://localhost:8000/deals/f749916f-8461-45b3-a4b1-037c398ffdea/photos
```

Expected:

```text
{"detail":"file_too_large"} 413 sent=0B
```

The response comes back immediately.

This proves:

A 100 MB photo upload is rejected before any of its body is sent or read, even without signing in.
