# Feature: Analysis narrative & PDF

**From build-plan:** feature 20
**Build attempt:** 1
**Status:** verified
**Branch:** feature/analysis-narrative-pdf

## Goal

Agents can add written prose to a deal's structured analysis: per-scenario `narrative`, `exit_logic` and `methodology`, plus optional top-level `notes`. The deal page shows that prose under each scenario's metrics. Anyone who can see the deal can download a PDF of it, generated on demand by the marketplace from the deal and its analysis.

## In scope

- Four new optional plain-text fields in the existing `analysis` object (feature 17): `AnalysisScenario.narrative`, `exit_logic` and `methodology`, and `DealAnalysis.notes`. Each defaults to `""` and holds at most 5,000 characters.
- No migration. `analysis` is jsonb, and stored analyses without the new keys read back with the defaults.
- `POST /agent/deals` accepts the new fields through the existing `analysis` object. Agents that leave them out keep working.
- `GET /deals/{id}` returns them inside `analysis`, with the same viewers and rules as feature 17.
- The deal page renders the prose for each scenario after its key metrics and inputs, under the headings "Narrative", "Exit logic" and "Methodology", and the top-level notes under "Notes" below the scenarios. Empty fields are left out.
- A new endpoint, `GET /deals/{id}/analysis.pdf`, for anyone who can see the deal; deals without a structured analysis get 404. The PDF contains:
  - a "Deal Marketplace" text heading;
  - the deal title, outcode, property types (with the PD subtype), asking price and yield (or "Yield not provided");
  - the deal's first photo when one is readable;
  - the analysis summary;
  - each scenario: name, summary, key metrics, inputs, narrative, exit logic, methodology, assumptions, risks and a comps table;
  - the notes, and a "Generated <date>" line.
- A "Download PDF" button in the Scenarios section of the deal page.
- A new backend dependency, **ReportLab**, pinned in `backend/requirements.txt`.
- Docs: the agent push section of AGENTS.md lists the new fields and their limits.

## Out of scope

- Markdown, HTML or any rich formatting in the prose. Line breaks are kept; nothing else is interpreted.
- Agent-side PDF generation, stored or cached PDFs, and emailing PDFs.
- Editing the analysis or prose in the operator deal form.
- Re-analysis (feature 15).
- Branding beyond a plain text heading (no logo or partner details), and photos other than the first.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then present one final review packet. Checkpoint commits are disabled. The independent review is required (a new dependency, a new file endpoint serving deal data, and more untrusted agent input), so after Verify passes `/implement` will ask for approval of one review checkpoint commit. `/complete` creates the final feature commit.

## Build steps

- [x] **Step 1: Prose fields.** Add `narrative`, `exit_logic` and `methodology` to `AnalysisScenario` and `notes` to `DealAnalysis` in `backend/app/schemas.py`. Each uses the existing `_text(0, 5000)` pattern with default `""`.
  **Done when:** focused tests in `backend/tests/test_deal_analysis.py` cover:
  - defaults and whitespace stripping;
  - the 5,000-character limit on each field;
  - that a stored feature-17 analysis without the keys validates with `""` defaults.

  API tests in `backend/tests/api/test_deal_analysis_api.py` show an agent push with prose returning it from `GET /deals/{id}`. The existing feature-17 tests still pass.
- [x] **Step 2: PDF builder.** Add ReportLab to `backend/requirements.txt` and rebuild the backend image (`docker compose up --build -d backend`). Add `backend/app/analysis_pdf.py` with `build_analysis_pdf(deal, analysis, photo: tuple[bytes, str] | None, generated_at: datetime) -> bytes`, using the ReportLab platypus layout described under Data / contracts.
  **Done when:** unit tests in `backend/tests/test_analysis_pdf.py` show that each of these returns bytes starting `%PDF-`:
  - a minimal analysis;
  - a full two-scenario analysis with prose, comps and notes;
  - text full of ReportLab markup characters (`<b>`, `&`, `<para>`, `<img src=x>`);
  - long prose that runs over several pages;
  - each of a JPEG, a PNG and a WebP photo;
  - a corrupt photo, which builds without the photo instead of failing.
- [x] **Step 3: PDF endpoint.** Add `GET /deals/{deal_id}/analysis.pdf` to `backend/app/routers/deals.py`. It:
  - checks visibility with `get_visible_deal_or_404`;
  - answers 404 `analysis_not_found` when `deal.analysis` is null;
  - reads the first photo's file off the event loop and skips it if missing;
  - builds the PDF in a threadpool, with `generated_at` from `app.security.now()`.

  It returns `application/pdf` with `Content-Disposition: attachment; filename="deal-<id>-analysis.pdf"` and `Cache-Control: private, no-store`.
  **Done when:** API tests show:
  - the operator, a partner and an investor who can see the deal each get 200 with the right headers and a `%PDF-` body;
  - a deal they can't see is 404 `deal_not_found`, the same as the detail endpoint;
  - a deal with no analysis is 404 `analysis_not_found`;
  - signed-out requests get 401;
  - a deal whose photo file is missing still returns a PDF.
- [x] **Step 4: Deal page.** Extend the `AnalysisScenario` and `DealAnalysis` types in `frontend/app/composables/useDeals.ts`. Render the prose in `frontend/app/components/DealScenario.vue` and the notes plus a "Download PDF" link in `DealScenarios.vue`. Add an `analysisPdfSrc(id)` helper next to `photoSrc`.
  **Done when:** `npm run build` passes, and in Chrome, with a test agent deal:
  - as the operator, the prose appears under the metrics in the tabs, empty prose fields are left out, and the notes appear;
  - Download PDF saves a file whose first bytes are `%PDF-`; I open it in Chrome and it shows the header, the photo, the scenarios and the prose;
  - as a partner who can see the deal, the same works;
  - there's no sideways scroll at 390px, contrast is at least 4.5:1 in light and dark, and there are no console errors.

  The test deals are deleted afterwards.
- [x] **Step 5: Docs.** Update the AGENTS.md agent push section for the new fields and limits.
  **Done when:** the section matches the contract below, and the sample push with prose returns 201.
- [x] **Step 6: Repair F-34 (table cells with many line breaks).** In `backend/app/analysis_pdf.py`, render metric, input and comps cells with their whitespace collapsed to single spaces (no `<br/>`), so a table row can never grow taller than a page. Prose, summaries and bullet lists keep their line breaks.
  **Done when:** unit tests in `backend/tests/test_analysis_pdf.py` build a PDF from a metric value, an input value and a comps cell made almost entirely of newlines (at the schema limits) without error, the existing PDF tests still pass, and F-34 is marked `fixed` for re-review.

## Files / areas

- `backend/requirements.txt` (ReportLab)
- `backend/app/schemas.py` (`AnalysisScenario`, `DealAnalysis`)
- `backend/app/analysis_pdf.py` (new)
- `backend/app/routers/deals.py` (PDF endpoint)
- `backend/tests/test_deal_analysis.py`, `backend/tests/api/test_deal_analysis_api.py`, `backend/tests/test_analysis_pdf.py` (new)
- `frontend/app/composables/useDeals.ts`, `frontend/app/components/DealScenarios.vue`, `frontend/app/components/DealScenario.vue`
- `AGENTS.md`

## Data / contracts

**New fields:**

| Field | Where | Type | Limits |
|---|---|---|---|
| `narrative` | `AnalysisScenario` | str | 0-5,000 chars, default `""` |
| `exit_logic` | `AnalysisScenario` | str | 0-5,000 chars, default `""` |
| `methodology` | `AnalysisScenario` | str | 0-5,000 chars, default `""` |
| `notes` | `DealAnalysis` | str | 0-5,000 chars, default `""` |

- **Text handling:** whitespace is stripped at the ends and line breaks inside are kept. `extra: "forbid"` still applies everywhere.
- **Storage:** `model_dump()` now always writes the four keys.
- **Errors:** an over-long value is the standard 422, for example `["body","analysis","scenarios",0,"narrative"]`.

**PDF endpoint:** `GET /deals/{deal_id}/analysis.pdf`, signed-in users only.

| Case | Response |
|---|---|
| Success | 200 `application/pdf`; headers `Content-Disposition: attachment; filename="deal-<uuid>-analysis.pdf"` (the id only, never the title) and `Cache-Control: private, no-store` |
| Not signed in | 401, as the other deal routes |
| Deal missing or not visible | 404 `deal_not_found` |
| Deal has no structured analysis | 404 `analysis_not_found` |
| Bad UUID | 422, as the other deal routes |

**PDF layout (ReportLab platypus, A4, built-in Helvetica):**
- **Header:**
  - "Deal Marketplace" and the title;
  - then outcode, the property types with the PD subtype label, the price formatted as £ with thousands separators, the yield or "Yield not provided", and the analysis summary;
  - the first photo, scaled to fit the page width at most 8 cm tall.
- **Scenarios:** each has a heading, then its summary, a key-metrics table, the inputs table, Narrative, Exit logic, Methodology, Assumptions and Risks as bullet lists, and the comps table (with header row, repeating across pages, small font, wrapping cells). Empty parts are left out.
- **Ending:** Notes, then "Generated DD Mon YYYY".
- **Escaping:** all deal and analysis text is XML-escaped before going into a `Paragraph`, and newlines become `<br/>`, so agent text can never inject ReportLab markup or images.
- **Photos:** JPEG, PNG and WebP go through ReportLab's image reader. If reading fails, the photo is logged and skipped.
- **Timeouts:** a PDF is built per request with no cache. The existing limits (at most 10 scenarios and 50 comps rows, 5,000-character prose) bound the work.

**Frontend:**
- **Prose:** rendered with text interpolation and `whitespace-pre-line`; no `v-html`. Headings keep the existing `aria-labelledby` pattern inside the scenario.
- **Download:** "Download PDF" is a `UButton` link to `${apiBase}/deals/{id}/analysis.pdf` with the `download` attribute. The session cookie goes with it the same way as photo URLs do today.

## Testing

- **Backend:** `docker compose exec backend pytest` is the gate, with the focused files while iterating. API tests run on `deal_test` only.
- **Dev database:** never run test code, fixtures or factories outside pytest.
- **Rebuild:** after adding ReportLab, rebuild the backend image with `docker compose up --build -d backend` before running tests.
- **Frontend:** `npm run build`, plus the Chrome checks in Step 4, using real agent pushes with the dev `AGENT_API_KEY`, which is never printed. Test deals are deleted afterwards.
- **Baseline:** `docker compose exec backend pytest` passed 412 tests when this spec was written.

## Notes for the AI

- Reuse `_text(0, 5000)` for the fields. Nothing in `get_deal` or the agent router needs to change: they already pass the whole object through `DealAnalysis`.
- **PDF module:**
  - Keep `analysis_pdf.py` free of database access. The route loads the deal, the analysis and the photo bytes and passes them in.
  - Use `xml.sax.saxutils.escape` for every `Paragraph`.
  - Reuse the PD subtype labels and property-type display names that already exist in the backend, where they exist. Otherwise map slugs with a small local dict and note it.
- **Pinning:** pin ReportLab to the exact version installed during the build, and confirm Pillow comes with it (ReportLab 4 depends on it). Add no other dependency.
- **Requirements file:** `backend/requirements.txt` currently ends without a trailing newline after `asyncpg`. Add the new line without joining it onto that one.
- **Reuse:** follow `partners.py`'s `Response(..., media_type=..., headers=...)` pattern for the PDF response.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":11803,"specSha256":"197cf034107de51757dd152b8d2b3006cbb62762c078960d441f451deea08e70","branch":"refs/heads/feature/analysis-narrative-pdf","head":"bc849ecd2badb868496215d8caee1870010f3fec","baseRef":"refs/heads/main","baseCommit":"46fd26e5dce06d9b222c394f7b18306e620fc1fa","sourceTree":"46d3b37873c04a40932352e4c4603ffb3ca98ce0","landing":"local-merge","absentOptional":[]} -->

## Independent review

**Status:** passed
**Target commit:** bc849ecd2badb868496215d8caee1870010f3fec
**Base commit:** 46fd26e5dce06d9b222c394f7b18306e620fc1fa
**Base ref:** main
**Spec hash:** 197cf034107de51757dd152b8d2b3006cbb62762c078960d441f451deea08e70
**Prepared by:** claude
**Builder model:** claude-opus-5-5
**Requested reviewer:** claude
**Requested model:** claude-opus-5-5
**Requested execution:** automatic
**Requested at:** 2027-01-02T11:11:53Z
**Workflow:** regular
**Check required:** no
**Reviewer adapter:** claude
**Reviewer model:** claude-opus-5-5
**Reviewer context:** fresh subagent
**Actual execution:** automatic
**Reviewed at:** 2027-01-02T11:15:00Z
**Scope:** current
**Lenses:** quality, security, performance, tests
**Verdict:** passed
**Check result:** not-required

### Handoff

Review the active spec and the complete `46fd26e5dce06d9b222c394f7b18306e620fc1fa..bc849ecd2badb868496215d8caee1870010f3fec` delta in a fresh
session or isolated subagent without the builder conversation. Run all Audit lenses from scratch.
Run Check when required above. Do not edit product code, accept findings, or
reuse the existing findings as the review scope.

### Commands

- `git rev-parse HEAD`, `git merge-base main HEAD`, `shasum -a 256 blueprint/context/current-feature.md`, `git status --porcelain`: pass (HEAD, base and spec hash match the request; only review.md dirty)
- `docker compose exec -T backend pytest -q`: pass (430 passed)
- `docker compose exec -T backend pytest tests/test_analysis_pdf.py tests/test_deal_analysis.py tests/api/test_deal_analysis_api.py -q`: pass (49 passed)
- `docker compose exec -T frontend npm run build`: pass
- Database-free probe of `app.analysis_pdf.build_analysis_pdf` in the backend container (in-memory `Deal` and `DealAnalysis` only, no session; script deleted afterwards): pass (14 worst-case inputs built; timings recorded in F-36)

### Evidence

- Reviewed the full `46fd26e..bc849ec` delta: backend/app/analysis_pdf.py, backend/app/routers/deals.py, backend/app/schemas.py, backend/requirements.txt, the three backend test files, frontend DealScenario.vue, DealScenarios.vue, useDeals.ts, pages/deals/[id]/index.vue, and AGENTS.md.
- Security: the PDF route uses `get_current_user` and `get_visible_deal_or_404` (same 404 `deal_not_found` as detail); visibility does not depend on reservation status, so skipping `expire_due` is harmless. Filename uses only the UUID. All Paragraph text goes through `xml.sax.saxutils.escape`; markup, CDATA, entities, control characters, emoji and RTL marks built without interpretation or error. Frontend prose uses interpolation only, no `v-html`.
- F-34 repair verified: `_cell` collapses whitespace for every table cell; worst-case wrapping at schema limits (10 narrow comps columns, wide-glyph short words, 50 rows) builds without `LayoutError`.
- ReportLab 5.2.0 pinned with its Pillow dependency (13.1.0 installed); requirements.txt newline handled.
- Tests cover defaults, limits, legacy stored analyses, every viewer role, hidden deal, missing analysis, 401, bad UUID, missing photo file, three photo formats and a corrupt photo.

### Findings

- F-34 [P2] closed (repair holds)
- F-36 [P3] open (new: newline-heavy prose at limits costs about 13 s per PDF build)
- F-33 [P3] open, F-35 [P3] open (re-examined, unchanged)
- No P0 or P1 finding is open or fixed.

### Remaining risk

- The Chrome checks in spec Step 4 (download, rendering, 390px, contrast, console) were not re-run: this reviewer was barred from using a browser.
- PDF visual output (layout, photo placement) was not inspected by eye; tests and probe only assert that valid PDFs are built.
- No lint, format, typecheck or dependency-vulnerability command is configured; ReportLab 5.2.0 and Pillow 13.1.0 were not scanned.
- F-35 and F-36 leave per-request PDF cost unbounded by a cache; acceptable at current scale.

## Findings

### 20/F-34 [P2] closed - A metric, input or comps cell with many line breaks makes the analysis PDF a 500

**File:** backend/app/analysis_pdf.py:105
**Found:** 2027-01-02 by /audit independent (scope: current; lenses: quality, security, performance, tests)
**Why it matters:** Every cell in `_rows_table` (metrics and inputs) and in the comps `Table` (backend/app/analysis_pdf.py:142) is an escaped `Paragraph` where each `\n` becomes `<br/>`. ReportLab table rows cannot split across pages. So a cell taller than the A4 frame (about 728 pt, about 72 lines at the 10 pt `SMALL` leading) makes `doc.build` raise `LayoutError`, and the route (backend/app/routers/deals.py:327) turns that into an unhandled 500. The schema accepts such input: a metric value of 120 chars made of about 118 newlines, or a comps cell of 200 chars made of about 198 newlines. A database-free probe of `build_analysis_pdf` in the backend container reproduced `LayoutError ... too large on page` for a metric value and a comps cell. Prose, summaries and bullet lists with the same abuse built fine. The text comes from the agent, so once pushed, that deal's PDF fails on every request while the deal page still works. P2 because it needs pathological input from the API-key agent and leaks nothing, but the spec promises a PDF for every deal with an analysis.
**Suggested fix:** Pick one: collapse runs of blank lines in table cells before building (or render cells without `<br/>`); pass `splitInRow=1` to these `Table`s; or catch `LayoutError` and retry with flattened cell text. Add a unit test with a newline-heavy metric value and comps cell. No current requirement is lost.
**Resolution:** Fixed in Step 6 (2027-01-02): metric, input and comps cells in backend/app/analysis_pdf.py now go through `_cell`, which collapses all whitespace (including newlines) to single spaces before escaping, so no table row can outgrow a page. Prose, summaries and bullets keep their line breaks. `test_newline_heavy_table_cells_still_build` in backend/tests/test_analysis_pdf.py reproduces the `LayoutError` without the fix (values at the schema limits with newlines between characters) and passes with it. Awaiting `/audit` to close. Re-examined 2027-01-02 by independent review of 46fd26e..bc849ec: repair holds. `_cell` (backend/app/analysis_pdf.py:95-97) collapses all whitespace with `" ".join(value.split())` before `escape`, and every metric, input, comps header and comps body cell goes through it (:133, :169); no `<br/>` reaches a table cell. A database-free probe of `build_analysis_pdf` built PDFs without error for worst-case wrapping at the schema limits: 10 comps columns of 40-char headers and 50 rows of 200-char cells made of 1-4 character wide-glyph words (`@`, `W`, `M`), and 30 metrics plus 30 inputs at 80/120 chars. Prose, summaries and bullets still keep line breaks via `_text`, and newline-heavy names, titles, summaries, bullets and prose also built. `test_newline_heavy_table_cells_still_build` passes. No new defect introduced. Closed.

## Try it now

Run or do:

1. Load the agent key: `set -a; . ./.env; set +a`
2. Push a deal with prose: `POST /agent/deals` with `X-API-Key: $AGENT_API_KEY`, `"source_reference":"TRY-20"`, `"photo_urls":["https://www.gstatic.com/webp/gallery/1.jpg"]` and `"analysis":{"scenarios":[{"name":"Refurb and sell","metrics":[{"label":"GDV","value":"£4.6m"}],"narrative":"Strong demand.\n\nSell on completion.","exit_logic":"Sell all units within 12 months."}],"notes":"Figures are indicative."}` (plus title, price_pence, property_types and outcode).
3. Signed in as `op@example.com` (link from Mailpit at http://localhost:8025), open the returned `url`, then click Download PDF and open the file.
4. Delete the deal from its page afterwards.

Expected:

Step 2 answers 201. The page shows Narrative (two paragraphs) and Exit logic under the GDV metric, no Methodology heading, and Notes below the scenario. The PDF, named `deal-<id>-analysis.pdf`, shows the header, photo, scenario, prose, notes and a "Generated" date.

This proves:

Agents can send plain-text prose with the analysis, the page shows it, and anyone who can see the deal can download a PDF built from it.
