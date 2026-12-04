# Fix: Full-width signed-in pages

**Type:** Fix
**Status:** verified
**Branch:** `fix/full-width-signed-in-pages`

## The problem

Feature 7a put every signed-in page inside Nuxt UI's dashboard shell (`frontend/app/layouts/default.vue`). The page slot sits directly in the `UDashboardPanel` body, which is a column flexbox (`flex flex-col`). Each page's `<main>` uses `mx-auto max-w-*`. On a flex item, auto side margins shrink the box to fit its content. So `max-w-*` acts only as a cap, and the page no longer stretches out to reach it.

Measured in Chrome at a 2056px viewport as an operator:

| Page | Cap | Actual `main` width |
| --- | --- | --- |
| `/deals` | `max-w-6xl` (1152px) | 1152px. Its wide filter grid fills the cap. |
| `/partners` | `max-w-6xl` (1152px) | 786px. It shrinks to the table. |
| `/invites` | `max-w-2xl` (672px) | 484px |

Giving `main` full width on `/invites` restored 672px. Every other signed-in page has the same cause: `/`, `/profile`, `/deals/{id}`, `/deals/new` and `/deals/{id}/edit`. Before 7a, `app.vue` wrapped pages in a block `div`, where `mx-auto max-w-*` filled up to the cap.

The user also wants every signed-in page to use the same width as Deals and Partners (`max-w-6xl`, 1152px), so the shell has one consistent content width. This is revised from Invites only, after `/profile` still looked narrower than Deals at its 672px cap.

## The fix

1. **Root cause, in the layout:** in `layouts/default.vue`, wrap the page `<slot />` in the panel's `#body` with a plain block `<div>`. As a flex item that `div` stretches across the panel's full width. Inside it, each page's `main` gets normal block sizing again: full width up to its `max-w-*`, centred by `mx-auto`. The shell still adds no landmark, so pages keep their single `<main>`. Panel scrolling (`overflow-y-auto` on the body) is unchanged.
2. **One signed-in width:** change `main` to `max-w-6xl` on every signed-in page that is narrower. The full-width cards then span the same width as the Deals filter card. Content and behaviour don't change.
   - `pages/invites.vue` (`max-w-2xl`)
   - `pages/index.vue` (`max-w-2xl`)
   - `pages/profile.vue` (`max-w-2xl`)
   - `pages/deals/[id]/index.vue` (`max-w-4xl`)
   - `pages/deals/new.vue` (`max-w-3xl`)
   - `pages/deals/[id]/edit.vue` (`max-w-3xl`)

**Must not break:**
- the public layout and its pages (`/login`, `/auth/verify`, `/invite/{token}`, `/s/{slug}`), which don't use this shell
- the `loadFailed` screen in `app.vue`
- the mobile slideover sidebar and the 390px layout, with no horizontal page scroll
- the 7b deal grid (1/2/3 columns)
- the public pages' own narrow caps, which stay unchanged
- one `main` landmark per page

## Build steps

- [x] **Step 1 - Block wrapper and Invites width** - Add the block wrapper (fix 1) and widen `pages/invites.vue` to `max-w-6xl`.

  *Done when:* in Chrome as an operator at a 2056px viewport, every signed-in page's `main` equals its cap, and `/deals`, `/partners` and `/invites` cards line up at 1152px.
- [x] **Step 2 - One width for all signed-in pages** - Change the remaining five signed-in pages to `max-w-6xl` (fix 2).

  *Done when:*
  - In Chrome at a 2056px viewport as an operator, `/`, `/deals`, `/partners`, `/invites`, `/deals/{id}`, `/deals/new` and `/deals/{id}/edit` each have a 1152px `main`, and their first cards line up at the same left and right edges.
  - As a partner, `/profile` is also 1152px wide, and its first card lines up with the cards on `/deals`.
  - At 390px wide no page scrolls horizontally, except the Partners table, which already overflowed before 7a.
  - Each page still has exactly one `main`.
  - Public pages render unchanged.
  - The console is clean.
  - `npm run build` and `docker compose exec backend pytest` pass.

## Verify

Sign in as an operator and open `/deals`, then `/partners`, then `/invites`. The filter card, the partners table card and the invite cards should all have the same width, edge to edge. Then open `/`, `/profile` (as a partner) and a deal's detail page: they should all be the same width too.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":4080,"specSha256":"4038ac88ecaabfdd9099beea0e826c1abd670b53579e64b83bb4462d9744dfbb","branch":"refs/heads/fix/full-width-signed-in-pages","head":"267918f5d4cd81aac82718af483bfe00f1da01b5","baseRef":"refs/heads/main","baseCommit":"267918f5d4cd81aac82718af483bfe00f1da01b5","sourceTree":"ff713ba1215dfce1f0ec2f007f1d4fbe8878210e","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

With the stack running (`docker compose up --build`), sign in as a partner on a wide window and open `/deals`, then `/profile`, then `/invites`.

Expected:

All three pages have the same content width, and their first cards line up at the same left and right edges.

This proves:

Every signed-in page now shares the Deals width, including My profile.
