# Feature: Investor appraisal layout

**From build-plan:** feature 7c
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/investor-appraisal-layout`

## Goal

Lay out the deal detail page (`/deals/{id}`) like the hero and headline-metrics sections of the Stitch appraisal mockup, using real deal data only:
- a two-column hero: the photo with its property-type badges on the left; the location line, title, operator actions and analysis summary on the right
- a row of headline metric cards
- the existing reservation panel with its "Reserve for 72 hours" CTA

Routes, API calls, the reservation and delete flows, and the loading, not-found and error states stay as they are.

## Design reference

- **Page:** [`blueprint/reference/appraisal.html`](../reference/appraisal.html):
  - **Hero:** `<section aria-label="Property appraisal overview">`, a 12-column grid from `lg`:
    - `col-span-5`: the image, with a badge row overlaid at the top left
    - `col-span-7`: a small location / reference line, the `h1`, a descriptive paragraph, and a 2-column facts grid
  - **Headline metrics:** `<section aria-label="Headline BRRR metrics">`, a row of metric cards. Each card has a label and a large value with a sub-line.
- **Look:** the 7a theme (teal / slate, Public Sans, semantic tokens, light and dark), and the 7b overlay-badge style. Ignore the mockup's Material palette, its mono font and its icon font.
- **Not taken from the mockup** (no backing data; the overview's open question says 7c uses existing fields only):
  - the "5-minute appraisal" label, planning-consent references, and the tenure / residential / net area / retail exit facts
  - the BRRR metrics (total net cost, rent, refinance value, capital released)
  - the BRRR financial appraisal, the comparable benchmarks, the data-sources note, the tenant line, and the recent sales table with its filter buttons
  - the `role="status"` on badges (they are static text)

## In scope

All changes are in `pages/deals/[id]/index.vue`, in the `ready` branch of the template.

- **Back link:** the "All deals" link stays at the top, unchanged.
- **Hero** (`section aria-label="Deal overview"`, `grid gap-6 lg:grid-cols-12`):
  - **Media (`lg:col-span-5`):**
    - The first photo fills an `aspect-[4/3]` frame with `object-cover`. With no photos, show the existing "No photos" placeholder in the same frame (`bg-elevated text-toned`).
    - Overlay the property-type tags at the top left as `UBadge color="neutral" variant="outline" class="bg-default"`, in a `ul` labelled "Property types".
    - Show any further photos as a thumbnail grid below the frame (`grid grid-cols-4 gap-2`, `aspect-square`, `object-cover`). They are not interactive.
    - Every image keeps its alt text, `"{title} photo {n}"`, and `loading="lazy"`.
  - **Details (`lg:col-span-7`):**
    - **Location line:** small `text-muted tabular-nums` text with the outcode, then `· {lat}, {lng}` when both are set. For operators only, add `Ref {source_reference}` at the right when it is set. This replaces today's separate Location and Source reference fields with the same visibility.
    - **Title:** the `h1` with the deal title. The operator's Edit and Delete buttons sit beside it, as today, and the delete confirm stays directly below, unchanged.
    - **Analysis summary:** a `section` labelled by an `h2` "Analysis summary" (small, `text-muted`), with the summary text in `whitespace-pre-line text-default`, or today's "No analysis summary yet." when empty.
- **Headline metrics** (`section aria-label="Headline metrics"`, `mt-6 grid gap-4 sm:grid-cols-3`), with one `UCard` per metric, each holding a `dl`:
  - "Asking price": `formatPrice(price_pence)`, large `font-semibold tabular-nums text-highlighted`
  - "Yield": `{yield_pct}%`, large `font-semibold tabular-nums text-primary`
  - "Status": today's `UBadge` (`STATUS_BADGES` colour, `variant="subtle"`)
- **Reservation:** the existing `<ReservationPanel :deal="deal" @changed="load" />`, placed directly after the metrics and unchanged. It still holds the "Reserve for 72 hours" CTA and the F-16 focus behaviour.
- **Removed as now redundant:** the old 3-column details `UCard` (its fields move into the hero, the location line and the metrics) and the separate Analysis summary card (it moves into the hero). Nothing is dropped.

## Out of scope

- Any mockup section without backing data (listed above), new deal fields, and backend or API changes.
- Changes to `ReservationPanel`, the reserve, cancel, sell and release flows, and the delete flow.
- A photo lightbox, carousel or other interactive gallery.
- The catalogue (7b) and the shell (7a), except Step 3's account-menu change (requested during 7c review).
- Open findings F-02, F-04, F-05, F-06, F-09, F-12, F-13 and F-17.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step commit prompts. `/complete` creates the final feature commit.

## Build steps

- [x] **Step 1 - Hero and headline metrics** - Restructure the `ready` branch of `pages/deals/[id]/index.vue` as described under In scope. Keep the script unchanged, apart from any import that is no longer used.

  *Done when:*
  - `npm run build` passes.
  - On `/deals/{id}` in Chrome at a wide viewport:
    - the hero shows the photo (or the placeholder) with type badges on the left; the location line, title and summary on the right; and further photos as thumbnails
    - the metrics row shows Asking price, Yield and Status
    - the reservation panel follows the metrics
  - Operators see Ref and the Edit and Delete buttons; investors and partners don't.
  - The page has one `main` and one `h1`.
  - The console is clean.
- [x] **Step 2 - Responsive, roles, states and dark-mode pass** - Check at 390px, `md` and `xl` widths, as an investor and as an operator, in light and dark mode. Fix any problem with semantic tokens or component props only.

  *Done when:*
  - Below `lg` the hero stacks (media first), and from `lg` it shows 5/7 columns, with no horizontal scroll at 390px.
  - A contrast scan of the page finds no text below AA (4.5:1 for small text) in either mode, including the overlay badges on a photo and on the placeholder.
  - As an investor: Reserve shows its confirm, focus moves to the confirm button, and Back returns focus to the "Reservation" heading (F-16).
  - As an operator: the in-page delete confirm opens and Cancel closes it (without deleting).
  - Loading, a not-found id, and the unexpected-error state render as before.
  - A deal without photos, a deal without coordinates and a deal with an empty summary each render their fallback.
  - The colour grep (`grep -rnE "bg-white|text-black|(bg|text|border|ring)-(red|green|amber|yellow|blue|emerald|zinc|slate|gray|teal)-[0-9]" frontend/app`) returns nothing.
  - `npm run build` and `docker compose exec backend pytest` pass.

- [x] **Step 3 - Profile link in the account menu** - Requested during 7c review. In `layouts/default.vue`, remove "My profile" from the sidebar `NAV` and add it to the bottom-left account popup (`accountMenu`), between the name/role label and Sign out, as a `to: '/profile'` item with the `i-lucide-user` icon. It shows for partners only, matching today's visibility (the auth middleware stays the authority). The navbar title on `/profile` stays "My profile".

  *Done when:*
  - As a partner: the sidebar no longer lists My profile; the account popup shows the name/role, My profile, then Sign out; choosing My profile opens `/profile` with the title "My profile"; on mobile the slideover closes after navigating.
  - As an operator and an investor: the popup shows only the name/role and Sign out.
  - Keyboard: the popup opens from the account button, and My profile is reachable with the arrow keys and Enter.
  - The console is clean, and `npm run build` passes.

## Files / areas

- `frontend/app/pages/deals/[id]/index.vue`: the template's `ready` branch only
- `frontend/app/layouts/default.vue`: Step 3 only (the sidebar nav list, the account menu items, and the page title)

## Data / contracts

- **No API, route or data changes.** The page reads the existing `Deal` from `GET /deals/{id}`:
  - `title`, `price_pence`, `yield_pct`, `status`, `property_type_tags`
  - `outcode`, `lat`, `lng`, `photos`, `analysis_summary`
  - `source_reference`, shown to operators only, as today
- **Reservation panel:** keeps its own data and permissions.
- **User text:** the title, summary, outcode, reference and tags render through interpolation or component props. The summary keeps `whitespace-pre-line`. No `v-html`.

## Testing

There is no frontend test runner, and this feature is a template change with no new logic. Evidence:
- `npm run build`
- the Chrome checks in each step's Done when (investor and operator, 3 widths, both modes, the F-16 focus moves, the delete confirm, each fallback and state)
- a contrast scan
- the colour grep

Backend `pytest` must keep passing, as a check that no backend files changed. Report exactly what ran.

## Notes for the AI

- **Overlay readability:** use 7b's overlay rule (solid or `bg-default` badges only over photos).
- **Headings:** keep the heading order as `h1` title, then `h2` "Analysis summary", then the panel's `h2` "Reservation". Metric cards use `dt`/`dd`, not headings.
- **Section labels:** use `aria-label` on the hero and metrics sections so they are distinct landmarks.
- **Width:** the page is `max-w-6xl` since the full-width fix, which suits the 12-column hero.
- **Fallback data:** to check the no-photo, no-coordinates and empty-summary fallbacks, use existing deals where possible. If one is missing, create a test deal as the operator through `/deals/new`, then delete it afterwards. Don't edit real deals.
- **Proportionality:** this is one template change. Add no new component, composable, dependency or config.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9965,"specSha256":"1fb25aa95f5d61137b88ba38defe6c3ea86bfb2de5240d1cfd2f9379d8183224","branch":"refs/heads/feature/investor-appraisal-layout","head":"b690231afbf45f284bfeaffe2f30f6957120bfe8","baseRef":"refs/heads/main","baseCommit":"b690231afbf45f284bfeaffe2f30f6957120bfe8","sourceTree":"25f809bc07e4d7870a9734551c21cad955821921","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

With the stack running (`docker compose up --build`), sign in as the operator and open any deal at http://localhost:3000/deals/{id} in a wide window. Then sign in as `partner@example.com` and click the account button at the bottom left of the sidebar.

Expected:

The deal page shows the photo with its type badges (and any extra photos as thumbnails) on the left, and the location line with Ref, the title with Edit and Delete, and the analysis summary on the right. Below are Asking price, Yield and Status cards, then the Reservation panel with "Reserve for 72 hours". On a narrow window the photo comes first. For the partner, the account popup lists the name and role, My profile, then Sign out; My profile opens /profile, and the sidebar has no My profile entry.

This proves:

The deal detail page follows the appraisal mockup's layout with real deal data and role-correct controls, and the profile link now lives in the account menu.
