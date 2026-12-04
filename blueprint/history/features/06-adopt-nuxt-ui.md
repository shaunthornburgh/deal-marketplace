# Feature: Adopt Nuxt UI

**From build-plan:** feature 6
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/adopt-nuxt-ui`
**Fixes:** F-06, F-09

## Goal

Move the frontend from hand-written Tailwind markup to the `@nuxt/ui` v4 component library, with an emerald primary colour and the plan's light, clean, investor-focused look. All routes, API calls, behaviour, messages and accessibility stay the same. Because every affected page is being rewritten, this feature also fixes the remaining live-region findings: F-06 and F-09.

## In scope

- Swap `@nuxtjs/tailwindcss` (Tailwind v3) for `@nuxt/ui` 4.13.1 with `tailwindcss` v4. This adds a CSS entry, `ui.fonts: false`, light mode only, and `app.config.ts` with `primary: 'emerald'`.
- Wrap the app in `<UApp>` in `app/app.vue`.
- Convert all 12 pages and 4 components to Nuxt UI components:
  - **Pages:** `index`, `login`, `auth/verify`, `invite/[token]`, `invites`, `deals/index`, `deals/[id]/index`, `deals/new`, `deals/[id]/edit`, `s/[slug]`, `profile`, `partners`.
  - **Components:** `DealForm`, `ReservationPanel`, `AccessRequests`, `CriteriaEditor`.
- Replace hard-coded grays with Nuxt UI semantic tokens (`bg-default`, `bg-muted`, `text-muted`, `border-default` and so on). Map status badges to `UBadge` colours.
- **F-06 and F-09:** every status and loading message announced through `aria-live` is moved into an always-rendered live region. Only its text changes, and no `aria-live` element is inserted with `v-if`. This covers all such messages (list below), not just the two files the findings name.

## Out of scope

- New pages, a site header or navigation redesign, a dark mode toggle, toasts, modals, and any new behaviour.
- Backend changes. Feature 7 (Stripe deposit) and anything later.
- Other open findings: F-02, F-04, F-05, F-12, F-13 and F-17.
- A frontend unit-test runner, or a browser test harness.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`: no per-step commit prompts. `/complete` creates the final feature commit. Never accept a review packet you have not read; split any diff too large to review.

## Build steps

- [x] **Step 1 - Install and wire Nuxt UI** - `npm uninstall @nuxtjs/tailwindcss`, then `npm install @nuxt/ui@4.13.1 tailwindcss@^4` (both pinned in the lockfile). Then:
  - **`nuxt.config.ts`:** set `modules: ['@nuxt/ui']`, `css: ['~/assets/css/main.css']` and `ui: { fonts: false, colorMode: false }` (light only; keep `ssr: false`, `runtimeConfig` and `app.head`).
  - **`app/assets/css/main.css`:** `@import "tailwindcss"; @import "@nuxt/ui";`.
  - **`app/app.config.ts`:** `ui.colors.primary = 'emerald'`, `ui.colors.neutral = 'zinc'`.
  - **`app/app.vue`:** wraps everything in `<UApp>`, keeping `NuxtRouteAnnouncer` and the `loadFailed` Retry screen. The Retry screen is converted to `UButton`.

  Existing pages keep their raw classes for now.

  *Done when:*
  - `npm run build` passes.
  - After `docker compose up --build -V frontend`, `/login` loads in Chrome with Nuxt UI styles, no console errors, and still-working Tailwind utility classes on unconverted pages.
- [x] **Step 2 - Home, auth, and invite pages** - Convert:
  - `pages/index.vue` and `pages/login.vue`
  - `pages/auth/verify.vue` and `pages/invite/[token].vue`
  - `pages/invites.vue` and `components/AccessRequests.vue`

  Use `UCard`, `UForm`/`UFormField` + `UInput`/`USelect`, `UButton`, `UBadge` and `UAlert`. Apply the live-region rule to `login.vue` (the sent message), `invites.vue` (the sent message), `auth/verify.vue` and `invite/[token].vue` (loading).

  *Done when:* in Chrome:
  - **Sign-in:** request a link, see the confirmation, open `/auth/verify` from Mailpit, and land on `/` with the role-based buttons.
  - **Invites:** sent, duplicate (inline error) and list badges; access requests approve, dismiss and the conflict message.
  - **Invite acceptance:** a valid token, plus invalid and expired.
  - `npm run build` passes and the console is clean.
- [x] **Step 3 - Deal pages and components** - Convert:
  - `pages/deals/index.vue` (filters with `USelect`/`UInput`, cards with `UCard`, empty and error states)
  - `pages/deals/[id]/index.vue` (metrics, photos, the in-page delete confirm)
  - `pages/deals/new.vue`, `pages/deals/[id]/edit.vue`, `components/DealForm.vue` (`UCheckboxGroup` for property types in a fieldset with a legend)
  - `components/ReservationPanel.vue` (countdown, in-page confirms, and the F-16 focus moves kept through `UButton` refs)

  Apply the live-region rule to edit (loading, uploading, saved) and to detail (loading).

  *Done when:* in Chrome:
  - **Investor:** filter the catalogue, use the URL query, see the empty-state Clear, and open a detail page.
  - **Reservation:** reserve, see the countdown and cancel. After Enter on Reserve, focus is on the confirm button; Back returns focus to the heading.
  - **Operator:** create a deal with inline field errors, upload and remove a photo, edit the price, delete through the confirm, then release and mark sold.
  - `npm run build` passes and the console is clean.
- [x] **Step 4 - Partner pages and components** - Convert:
  - `pages/s/[slug].vue` (profile and request form)
  - `pages/profile.vue` (specialisms, Copy link, form)
  - `pages/partners.vue` (`UTable` or a styled table, inline slug edit)
  - `components/CriteriaEditor.vue`

  Remove any remaining hard-coded gray classes.

  *Done when:* in Chrome:
  - **Signed-out landing page:** see the request form, the inline phone error, and success.
  - **Partner:** edit the profile, see the specialisms and use Copy.
  - **Operator:** on `/partners`, see the slug errors and save criteria (including an invalid outcode error).
  - **Investor:** gets redirected away from `/profile` and `/partners`.
  - `grep -rn "gray-[0-9]" frontend/app` returns nothing. `npm run build` and `docker compose exec backend pytest` pass.

## Files / areas

Frontend (`frontend/`):

- `package.json`, `package-lock.json` - drop `@nuxtjs/tailwindcss`; add `@nuxt/ui`, `tailwindcss`
- `nuxt.config.ts` - module, css, `ui` options
- `app/assets/css/main.css` (new), `app/app.config.ts` (new), `app/app.vue`
- `app/pages/**` (12 pages) and `app/components/**` (4 components)
- `app/composables/useDeals.ts`, `usePartners.ts` - only if badge colour maps move there (`STATUS_BADGES` / `REQUEST_BADGES` become colour names)

Project:

- `blueprint/context/findings.md` - F-06 and F-09 marked `fixed` after their checks pass

## Data / contracts

- **No API, route or data changes.** Every page keeps its URL, API calls, query-string behaviour, error-to-message mapping and redirects exactly as before.
- **Status badge colours (`UBadge`):**

| Status | Colour |
| --- | --- |
| deal `available` | `success` |
| deal `reserved` | `warning` |
| deal `sold` | `neutral` |
| invite `pending` | `warning` |
| invite `accepted` | `success` |
| invite `expired` | `neutral` |
| access request `pending` | `warning` |
| access request `approved` | `success` |
| access request `dismissed` | `neutral` |

- **Live-region rule (F-06/F-09):**
  - Each page or component that announces status keeps one always-rendered `<p aria-live="polite">` (or `role="status"`) whose text is empty until set. Loading messages may stay as `v-if` text, but must not carry `aria-live`.
  - Error messages keep `role="alert"`.
  - Messages in scope:
    - login sent, invite sent, verify "Signing you in…"
    - invite-acceptance loading
    - deal detail and edit loading, edit uploading, edit saved
    - plus the regions that already comply (catalogue, access requests, reservation, profile, partners, criteria, landing)
- **Form accessibility to preserve:**
  - every input has a label (`UFormField label`)
  - field errors are linked to their inputs (`UFormField` `error` prop, or the existing `aria-describedby` ids)
  - checkbox groups sit in a fieldset with a legend
  - submit is disabled or loading while a request is in flight
  - in-page confirms use `role="alertdialog"`
  - no `window.confirm`

## Testing

There is no frontend test runner. Evidence comes from `npm run build`, a full Chrome walkthrough of every route as each role (listed in each step's Done when), and a clean console. Backend pytest must keep passing, as a check that no backend files changed. Report exactly what ran.

## Notes for the AI

- **Installing dependencies:** run `npm install` on the host (`frontend/`). Then ask the user before recreating the frontend container with `docker compose up --build -V frontend`: the anonymous `node_modules` volume must be renewed.
- **Tailwind v4:** a few v3 utilities change in v4 (for example `shadow-sm` becomes `shadow-xs`, `ring` widths, `rounded-sm` becomes `rounded-xs`). Use Nuxt UI component props rather than porting old classes one for one.
- **Focus with `UButton`:** a `ref` on a component gives the component instance, so focus with `(btn.value?.$el as HTMLElement)?.focus()`. Keep the F-16 behaviour exactly: focus moves to the confirm button when it opens and back to the `tabindex="-1"` heading when it closes.
- **File inputs:** keep the native `<input type="file" multiple accept=…>` on the deal edit page, inside `UFormField`. The upload loop, per-file errors and the 20-photo cap stay unchanged. Don't swap in a drag-and-drop widget.
- **No `v-html`:** render user text with interpolation only. The summary and bio keep `whitespace-pre-line`.
- **No new state management, layouts or i18n.** This is a conversion.
- **Coding standards:** `coding-standards.md` Styling already describes Nuxt UI usage. Follow it, and don't edit it in this feature.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9714,"specSha256":"f16ced7639d4a0760857862db7a244be8d8075277e83d16b1b49e7593e47dc4c","branch":"refs/heads/feature/adopt-nuxt-ui","head":"e959e9cf55aab387b8f851dda8b288e9e0f9b941","baseRef":"refs/heads/main","baseCommit":"e959e9cf55aab387b8f851dda8b288e9e0f9b941","sourceTree":"b1de06e1f78d54a26943eebc8a857e6fd4a559bd","landing":"local-merge","absentOptional":[]} -->

## Try it now

With the stack running (`docker compose up`):

1. Open http://localhost:3000/login, request a link for `partner@example.com`, then open the email in Mailpit (http://localhost:8025) and follow the link.
2. On `/profile`, look at the emerald styling, click **Copy**, and save the profile.
3. Sign in as `op@example.com` and go to `/partners`. Type `pat-partner` into another partner's slug and click **Save**: an inline "That slug is already taken." error appears.
4. Go to `/deals` and try the filters. The status badges are green for available, amber for reserved and gray for sold.
