# Feature: Deal listing cards

**From build-plan:** feature 7b
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/deal-listing-cards`

## Goal

Restyle the deal cards on the `/deals` catalogue to follow the card in the Stitch listings mockup, using real deal data only:
- a photo with status and property-type badges over it
- a header with the outcode and title
- a KPI strip (asking price, yield)
- a footer

The filters, the URL query behaviour, the API calls and the loading, empty and error states stay exactly as they are.

## Design reference

- **Card:** [`blueprint/reference/listings.html`](../reference/listings.html), the `#deals-grid` section. Each `<article>` has:
  - a 16:10 image with a badge row overlaid at the top left (type, status)
  - a header with a small location line above the title
  - a 3-column metric strip, separated by a top border (Asking / Net yield / BMV)
  - a bordered footer with an activity line and an action
- **Grid:** 1 column, then 2 from `md`, then 3 from `xl`, with cards stretched to equal height.
- **Look:** the 7a theme: teal primary, slate neutral, Public Sans, semantic tokens, light and dark mode. Ignore the mockup's Material palette, its mono font and its icon font.
- **Not taken from the mockup** (no backing data, or decided out for 7b):
  - the KPI summary row (Active listings, Buyer enquiries, Under offer, Est. sourcing fees)
  - the status tabs, the strategy filter and the sort dropdown
  - the page subtitle and Export CSV
  - BMV, views and enquiries, city names, `#DM-…` listing references, and Manage / View offer buttons
  - the `role="status"` on badges. The badges are static text, not live regions.

## In scope

- **Card markup in `pages/deals/index.vue`**, still one `NuxtLink` per card to `/deals/{id}`, laid out top to bottom:
  - **Media:** `aspect-[16/10]`, the first photo (`object-cover`, `loading="lazy"`, alt `"{title} photo 1"` as today), or the existing "No photo" placeholder (`bg-elevated text-toned`).
  - **Badge overlay, top left over the media, wrapping:**
    - the status badge, `variant="solid"` with today's `STATUS_BADGES` colour
    - every property-type tag as `color="neutral" variant="outline"` with an opaque `bg-default`
    - type badges keep their `ul` labelled "Property types"
  - **Header:**
    - the outcode on a small `text-muted` line with `tabular-nums`
    - the title as the card's `h2` (`text-highlighted`, at most 2 lines with `line-clamp-2`; the full text stays in the DOM)
  - **KPI strip:** a 2-column `dl` with a top border:
    - "Asking": `formatPrice(price_pence)`
    - "Yield": `{yield_pct}%` in `text-primary`
    - labels `text-xs text-muted`, values `font-semibold tabular-nums`
  - **Footer:** a top border, pinned to the bottom (`mt-auto`):
    - on the left, today's reservation line when `deal.reservation` is set ("Your reservation · {time} left" / "Back in · {time}", `text-warning`), otherwise nothing
    - on the right, a decorative "View deal" label with an `i-lucide-arrow-right` icon (`aria-hidden` icon; plain text, not a nested button or link)
- **Grid:** `grid-cols-1 md:grid-cols-2 xl:grid-cols-3`, `items-stretch`. Cards fill their cell (`h-full flex flex-col`).
- **States:** the hover ring and the `focus-visible` outline on the card link stay. Sold, reserved and available cards differ only by badge and footer.

## Out of scope

- The KPI summary row, the status tabs, sorting and any new filters. The filter card and its query parameters are unchanged.
- The deal detail page (7c), the shell (7a, done), the New deal buttons, and the backend and API.
- A separate card component. The card stays inline in the catalogue page, its only user.
- Live-ticking countdowns. The reservation time is computed at render, as today.
- Open findings F-02, F-04, F-05, F-06, F-09, F-12, F-13 and F-17.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step commit prompts. `/complete` creates the final feature commit.

## Build steps

- [x] **Step 1 - Card and grid markup** - Replace the card template and grid classes in `pages/deals/index.vue` as described under In scope. Reuse `STATUS_BADGES`, `formatPrice`, `formatTimeLeft`, `timeUntil` and `photoSrc` from `useDeals`, and keep the script logic unchanged.

  *Done when:*
  - `npm run build` passes.
  - On `/deals` in Chrome, a card with a photo and a card without one both show the overlay badges, outcode, title, Asking and Yield, and a footer.
  - A reserved deal shows its reservation line, as today.
  - Each card is one link to its detail page.
  - The console is clean.
- [x] **Step 2 - Responsive, roles and dark-mode pass** - Check the catalogue at 390px, `md` and `xl` widths, as an investor and as an operator, in light and dark mode. Fix any problem with semantic tokens or component props only.

  *Done when:*
  - The grid shows 1, 2 and 3 columns at those widths, with equal-height cards whose footers line up.
  - Overlay badges stay readable on a photo and on the placeholder in both modes.
  - A contrast scan of visible card text finds nothing below AA (4.5:1 for small text) in either mode.
  - Keyboard Tab reaches each card with a visible focus ring.
  - The loading, empty ("No deals match these filters" with Clear, and "No deals yet"), invalid-filter and unexpected-error states still render as before.
  - `grep -rnE "bg-white|text-black|(bg|text|border|ring)-(red|green|amber|yellow|blue|emerald|zinc|slate|gray|teal)-[0-9]" frontend/app` returns nothing.
  - `npm run build` and `docker compose exec backend pytest` pass.

## Files / areas

- `frontend/app/pages/deals/index.vue`: the card template and grid classes only

## Data / contracts

- **No API, query, route or data changes.** Cards read the existing `Deal` fields:
  - `title`, `price_pence`, `yield_pct` (a decimal string)
  - `status`, `property_type_tags`, `outcode`, `photos`
  - `reservation` (`expires_at`, `is_mine`), as returned by `GET /deals`
- **Order:** the API order is unchanged (newest first).
- **Not shown on cards:** `source_reference` stays operator-only on the detail page.
- **User text:** the title, outcode and tags render through interpolation or component props. No `v-html`.

## Testing

There is no frontend test runner, and this feature adds no logic: it is template and classes only. Evidence:
- `npm run build`
- the Chrome checks in each step's Done when (investor and operator, 3 widths, both modes, keyboard focus, every list state)
- a contrast scan
- the grep in Step 2

Backend `pytest` must keep passing, as a check that no backend files changed. Report exactly what ran.

## Notes for the AI

- **Accessibility:**
  - The whole card is one link, so don't add buttons or links inside it.
  - The "View deal" label is plain text with an `aria-hidden` icon.
  - Badges are plain text, not `role="status"`.
  - Use `dl`/`dt`/`dd` for the KPI strip.
- **Overlay readability:** use solid status badges and type badges on `bg-default`. Don't place subtle or tinted badges over photos.
- **7a contrast overrides:** primary, success, warning and error use darker shades in light mode via `main.css`. Use semantic colour props and tokens so those overrides apply.
- **Font:** keep Public Sans with `tabular-nums` for figures. Don't use `font-mono`.
- **Proportionality:** this is one template change. Add no new composable, component, dependency or config.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":7514,"specSha256":"6a49f8227f1d3003d599bde4cac4f69f4336a0442945c3832bb74b7e41a53641","branch":"refs/heads/feature/deal-listing-cards","head":"dd940237a82b0268fc035d45b61d8fdc98babd51","baseRef":"refs/heads/main","baseCommit":"dd940237a82b0268fc035d45b61d8fdc98babd51","sourceTree":"3b855e3ebe91715a92de042f1a68148a30cbfcd6","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

With the stack running (`docker compose up --build`), sign in as any user and open http://localhost:3000/deals.

Expected:

Each deal is a card with a status badge and its property-type badges over the photo or "No photo" area. Below that are the outcode, the title, an Asking / Yield strip with the yield in teal, and a footer with "View deal →". Cards sit 3 across on a wide window, 2 on a medium one and 1 on a phone, at equal heights.

This proves:

The catalogue cards now follow the listings mockup's layout using real deal data, in a responsive grid.
