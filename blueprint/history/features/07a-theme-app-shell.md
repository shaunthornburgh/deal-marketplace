# Feature: Theme & app shell

**From build-plan:** feature 7a
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/theme-app-shell`

## Goal

Give the signed-in app the look of the reference repo `shaunthornburgh/jv-hub` and the shell layout of the Stitch listings mockup:
- **Look:** primary teal (changed from jv-hub's blue at the user's request), neutral slate and the Public Sans font. Light is the default, with a colour-mode toggle for dark.
- **Shell:** a left sidebar with role-based navigation and a sticky top bar.

Page content, routes, API calls and behaviour stay the same. Listing cards (7b) and the appraisal layout (7c) come later.

## Design reference

- **Layout:** [`blueprint/reference/listings.html`](../reference/listings.html), the Stitch mockup. Use it for the shell only:
  - **Sidebar (`<aside>`, 240px):** brand at the top, grouped nav links, and the user's name with their organisation at the bottom.
  - **Top bar (sticky `<header>`):** a breadcrumb-style page title on the left; the primary action on the right ("List new deal").
  - [`settings.html`](../reference/settings.html) uses the same shell.
- **Look:** jv-hub `frontend/app/app.config.ts` (`primary: 'blue'`, `neutral: 'slate'`), `frontend/app/assets/css/main.css` (`--font-sans: 'Public Sans', sans-serif`), and `frontend/app/app.vue`:
  - a `UDropdownMenu` account menu, with the name as a label and the role as its description
  - a `UColorModeButton`
  - lucide icons
- **Not taken from the mockup:**
  - its green Material palette, fonts and Material Symbols icons (jv-hub's colours and font win, per the build plan)
  - quick search / ⌘K, notifications, nav counts, and links to things that don't exist (buyer enquiries, offer pipeline, deal packs, sourcing fees, compliance, settings)

## In scope

- **Theme:**
  - `app.config.ts`: `primary: 'teal'`, `neutral: 'slate'`.
  - `main.css`: `@theme static { --font-sans: 'Public Sans', sans-serif; }`.
  - `nuxt.config.ts`: turn on `ui.fonts` so `@nuxt/fonts` self-hosts Public Sans; turn on colour mode with `colorMode: { preference: 'light', fallback: 'light' }`.
  - Add `@iconify-json/lucide`, pinned, so icons are bundled locally instead of fetched from the Iconify API.
- **Layouts:**
  - **`app/layouts/default.vue`, the signed-in shell:** `UDashboardGroup`, `UDashboardSidebar` and a sticky `UDashboardNavbar`.
  - **`app/layouts/public.vue`, a centred, shell-free layout:** used by `/login`, `/auth/verify`, `/invite/[token]` and `/s/[slug]` via `definePageMeta({ layout: 'public' })`.
  - `app.vue` keeps `UApp`, `NuxtRouteAnnouncer` and the `loadFailed` Retry screen. It renders `<NuxtLayout>` otherwise.
- **Sidebar navigation (`UNavigationMenu`, vertical, lucide icons)**, by role. It mirrors today's home-page buttons and middleware rules:

  | Item | Route | Roles |
  | --- | --- | --- |
  | Home | `/` | all |
  | Deals | `/deals` | all |
  | Invites | `/invites` | operator, partner |
  | Partners | `/partners` | operator |
  | My profile | `/profile` | partner |

  The sidebar footer has an account `UDropdownMenu`, with the user's name as the label, the role as the description, and **Sign out**.
- **Top bar:**
  - the current page's nav label as its title ("Deal Marketplace" when no item matches)
  - the mobile sidebar toggle
  - `UColorModeButton`
  - for operators only, a primary **New deal** button linking to `/deals/new`, matching the mockup's "List new deal"
- **Mobile:** below `lg`, the sidebar collapses into `UDashboardSidebar`'s default slideover, opened from the top-bar toggle.
- **Page cleanup:**
  - Remove the now-redundant "Home" back links on `deals/index`, `invites`, `profile` and `partners`.
  - Each page keeps its own `<main>`, heading and content.
- **Dark mode pass:** every page and component stays readable in dark mode. Replace any remaining hard-coded light-only colour (such as `bg-white`, `text-black`, `ring-*-200` or `border-*-200` outside semantic tokens) with semantic tokens.

## Out of scope

- 7b listing cards and 7c appraisal layout. The catalogue and detail page bodies are unchanged.
- Quick search, notifications, nav badges and counts, organisation names, avatars and photo uploads.
- Any mockup section without backing data.
- A collapsible desktop sidebar or a resizable sidebar.
- New routes, backend changes, and Stripe (feature 8).
- Removing the home page's role-based buttons or its Sign out button. They stay as they are.
- Open findings F-02, F-04, F-05, F-06, F-09 (awaiting `/audit`), F-12, F-13 and F-17.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Theme, font, colour mode and icons** - Make these changes:
  - `npm install @iconify-json/lucide` (pinned in the lockfile).
  - Set `app.config.ts` colours to teal and slate.
  - Add the `--font-sans` override to `main.css`.
  - In `nuxt.config.ts`, remove `fonts: false` and `colorMode: false` from `ui`, and add `colorMode: { preference: 'light', fallback: 'light' }`.

  Ask the user before recreating the frontend container with `docker compose up -d --build -V --no-deps frontend`.

  *Done when:*
  - `npm run build` passes, and `/login` in Chrome shows teal primary buttons.
  - Computed `font-family` on body starts with `Public Sans`, served from the app's own origin (`/_fonts/...` in the network list), not Google.
  - `<html>` has class `light` on first load.
  - The console is clean.
- [x] **Step 2 - Layouts and shell** - Make these changes:
  - Add `layouts/default.vue` (sidebar, navbar, nav table above, account menu, operator New deal button, colour-mode button) and `layouts/public.vue`.
  - Set `layout: 'public'` on the 4 public pages.
  - Switch `app.vue` to `<NuxtLayout>`.
  - Remove the 4 "Home" back links.

  If **Sign out** fails in the account menu, show the existing `UNEXPECTED_ERROR` text in a `role="alert"` element in the sidebar footer. It succeeds through `useAuth().logout()` as today.

  *Done when:* in Chrome:
  - **Nav by role:** the operator, partner and investor each see exactly their nav items from the table. The current item has `aria-current="page"`, and the top-bar title matches it.
  - **Operator actions:** New deal opens `/deals/new`; the investor and partner don't see it.
  - **Sign out:** account menu → Sign out lands on `/login`.
  - **Public pages:** `/login`, `/auth/verify`, `/invite/<bad token>` and `/s/pat-partner` render without the sidebar.
  - **Mobile:** at 390px wide the sidebar is hidden, and the toggle (with an accessible name) opens it as a slideover. Choosing a link navigates and closes it.
  - Each page has exactly one `main` landmark.
  - `npm run build` passes and the console is clean.
- [x] **Step 3 - Dark mode pass** - Toggle dark mode and walk every route as each role:
  - `/`, `/deals` (with and without results), deal detail with the reservation panel, `/deals/new` and edit with field errors, `/invites`, `/partners` with criteria open, `/profile`
  - the public pages
  - the `loadFailed` screen

  Fix any unreadable or light-only colours using semantic tokens or component props.

  *Implementation note:* the contrast scan found Nuxt UI's light-mode 500 shades below AA (white on blue-500 buttons 3.76:1, soft success badge 2.02:1). After the switch to teal, teal-600 still fails with white text (3.74:1), so primary uses teal-700 (5.47:1). `main.css` overrides `--ui-primary/success/warning/error` to darker shades under `:root:not(.dark)` only; the "No photo(s)" placeholders use `text-toned`. Dark mode keeps Nuxt UI's defaults.

  *Done when:*
  - `grep -rnE "bg-white|text-black|(bg|text|border|ring)-(red|green|amber|yellow|blue|emerald|zinc|slate|gray)-[0-9]" frontend/app` returns nothing.
  - In Chrome, every route listed above is readable in dark mode, including badges, alerts, field errors and the in-page confirms.
  - The chosen mode persists across a reload.
  - Switching back to light restores the light look.
  - `npm run build` and `docker compose exec backend pytest` pass.

## Files / areas

Frontend (`frontend/`):

- `package.json`, `package-lock.json` - add `@iconify-json/lucide`
- `nuxt.config.ts` - `ui` fonts and colour mode on, `colorMode` preference
- `app/app.config.ts`, `app/assets/css/main.css`, `app/app.vue`
- `app/layouts/default.vue`, `app/layouts/public.vue` (new)
- `app/pages/login.vue`, `auth/verify.vue`, `invite/[token].vue`, `s/[slug].vue` - `definePageMeta({ layout: 'public' })`
- `app/pages/deals/index.vue`, `invites.vue`, `profile.vue`, `partners.vue` - remove "Home" back link
- any page or component the dark mode pass shows needs a colour fix

Project:

- `blueprint/reference/` - mockups (already moved here from `prototypes/`)

## Data / contracts

- **No API, route, middleware or data changes.** The nav only shows links the middleware already allows for that role. The middleware stays the authority for access.
- **Colour mode:** the user's choice is stored client-side by `@nuxtjs/color-mode` (localStorage). The default is `light`, and it ignores the OS preference until the user picks a mode.
- **Fonts:** Public Sans is self-hosted by `@nuxt/fonts`. Fonts are downloaded at build or dev time, and the browser never loads Google Fonts.
- **User text:** the user's name in the account menu is rendered through component props or interpolation. No `v-html`.

## Testing

There is no frontend test runner. Evidence comes from `npm run build`, the Chrome checks in each step's Done when (all three roles, mobile width, both colour modes), a clean console and the grep in Step 3. Backend pytest must keep passing, as a check that no backend files changed. Report exactly what ran.

## Notes for the AI

- **Nuxt UI dashboard components:** use `UDashboardGroup` / `UDashboardSidebar` / `UDashboardPanel` / `UDashboardNavbar` from the installed `@nuxt/ui` 4.13.1. Don't hand-build a sidebar.
  - Check each component's slots and props in `node_modules/@nuxt/ui/dist/runtime/components/` before use.
  - The shell must not add a second `<main>`, because pages own theirs.
- **Navigation:** derive nav items from `useAuth().user.role` in a computed. Don't duplicate the middleware's rules elsewhere.
- **Fonts in Docker:** `@nuxt/fonts` fetches Public Sans during dev and build. If the container can't reach the network, stop and report it rather than vendoring font files.
- **F-16:** the ReservationPanel focus moves (confirm button, then the `tabindex="-1"` heading) must still work inside the panel's scroll container. Re-check them in Step 3.
- **Accessibility:**
  - Keep a visible focus ring in both modes.
  - The nav is a labelled `nav`.
  - The mobile toggle and colour-mode button have accessible names.
  - Light and dark text keep AA contrast. Use the semantic tokens (`text-muted`, `text-highlighted` and so on).
- **Proportionality:** two layouts, one config change and one icon package. No new composables or stores, unless the shell needs a tiny nav-items computed. That lives in the layout.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":11254,"specSha256":"c2d61dacfec62d8783b1e29209d90af554a927c4d52a42219649cb0f64612217","branch":"refs/heads/feature/theme-app-shell","head":"43fcfc8b678fb0971c6207842787729f6f03c7ae","baseRef":"refs/heads/main","baseCommit":"43fcfc8b678fb0971c6207842787729f6f03c7ae","sourceTree":"514560b810cbf842e0a1ceda85196f2a4593ffa6","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

With the stack running (`docker compose up --build`), sign in as an operator, open http://localhost:3000/deals, then click the moon icon in the top bar and reload.

Expected:

A left sidebar shows Home, Deals, Invites and Partners, with Deals highlighted. The top bar shows "Deals", a teal **New deal** button and the moon icon. After the click the page turns dark, and it stays dark after the reload.

This proves:

The new shell's role-based nav and current-page title, the operator-only top-bar action, and that the colour-mode choice persists.
