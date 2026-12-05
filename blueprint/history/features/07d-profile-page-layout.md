# Feature: Profile page layout

**From build-plan:** feature 7d
**Build attempt:** 1
**Status:** verified
**Branch:** `feature/profile-page-layout`

## Goal

Lay out the partner profile page (`/profile`) like the identity section of the Stitch settings mockup, using only the data the page already has:
- a page heading with a short subtitle
- one identity card, with a header (avatar, name, role badge, landing link) and the existing data below it

The data is the display name, bio, property-type tags, location criteria and landing link. The page stays partners only. The API calls, the save and copy behaviour, and the loading and error states stay as they are.

## Design reference

- **Page:** [`blueprint/reference/settings.html`](../reference/settings.html), the page heading and `<section aria-label="Sourcer profile">` only:
  - **Page heading:** an `h1` with a muted one-line description below it.
  - **Identity card:**
    - **Header row:** a round avatar, then the `h2` name with a badge beside it, a muted sub-line below them, and a bottom border separating the header from the form.
    - **Form:** a 2-column field grid from `md`, with the submit button right-aligned in a full-width row.
- **Look:** the 7a theme (teal / slate, Public Sans, semantic tokens, light and dark). Ignore the mockup's Material palette, its mono font and its icon font.
- **Not taken from the mockup** (decided in the build plan; there is no backing data):
  - the photo and "Change photo", the "PRS verified" badge, and the job title / company sub-line
  - the work email, mobile phone, company name and Companies House number fields
  - the compliance, payouts, notification preferences, two-factor and deactivate sections
  - the "Changes saved" banner (the existing inline status stays)
  - the mockup's top-bar search, notifications and "List new deal" (the shell is 7a)

## In scope

All changes are in the template of `pages/profile.vue`.

- **Page heading:**
  - The `h1` stays "My profile".
  - Add a muted subtitle: "Your partner identity and landing page."
- **States:** "Loading..." and the error alert stay as they are, below the heading.
- **Identity card** (one `UCard` holding a `section aria-labelledby="identity-heading"`, replacing today's three cards). It has three parts, in this order:
  1. **Header row** (bottom border, stacked on mobile, in a row from `sm`):
     - **Avatar:** `UAvatar` with the saved display name as `alt`, so it shows initials. Mark it `aria-hidden="true"`, because the name is right beside it.
     - **Name:** an `h2 id="identity-heading"` with the *saved* display name. It updates after a successful save, not while typing. Beside it, a `UBadge` "Partner" (`color="neutral" variant="subtle"`).
     - **Landing link:** below the name, the landing-page link (same `ULink`, `target="_blank" rel="noopener"`, `break-all`) and the existing "Copy" button. The copy-status line keeps its always-rendered `aria-live="polite"` element.
  2. **Specialisms** (read-only, shown when `criteria` is loaded): a `dl` in a 2-column grid from `md`:
     - **"Property types":** the tags as outline `UBadge`s in a `ul aria-label="Property types"`, or "All property types" when there are none (the same rule as `describeTypes`).
     - **"Location":** the `describeLocation(criteria)` text.
     - **Note:** the existing note stays below the grid: "Set by the Deal Marketplace team. You and your investors see deals that match these."
  3. **Form** (separated by a top border), a grid with 2 columns from `md`:
     - **Display name:** the existing field, unchanged.
     - **Bio:** the existing field, spanning both columns (`md:col-span-2`), unchanged.
     - **Footer row** (`md:col-span-2`): the status line on the left, keeping its always-rendered `aria-live` element. The submit button is on the right, labelled "Save profile changes" (or "Saving..." while saving).
     - **Errors:** the form-level error alert stays at the top of the form.
- **Removed as now redundant:** the separate "Your landing page" and "Your specialisms" cards. Their content moves into the identity card, and nothing is dropped.

## Out of scope

- Any mockup section or field without backing data (listed above), new profile fields, and backend or API changes.
- The routes and access: `/profile` stays partner-only through the existing auth middleware. Investors and the operator keep their current routes and get no profile page.
- The account menu's "My profile" link (7c) and the home page's "My profile" button.
- Editing property types or location: they stay operator-set on `/partners`.
- Open findings F-02, F-04, F-05, F-06, F-09, F-12, F-13 and F-17.

## Build loop

`workflow.stepReview` is `feature`: build all steps, then produce one feature-level review packet. `workflow.checkpointCommits` is `disabled`, so there are no per-step commit prompts. `/complete` creates the final feature commit.

## Build steps

- [x] **Step 1 - Identity card** - Restructure the `pages/profile.vue` template as described under In scope. Change the script only to keep the saved display name for the header: set it on load and after a successful save. Do not change the API calls, validation mapping or copy logic.

  *Done when:*
  - `npm run build` passes.
  - As a partner on `/profile` in Chrome at a wide viewport:
    - The heading and subtitle show, then one identity card. Its header has initials, the display name, the Partner badge, the landing link and Copy.
    - The specialisms show the tags as badges and the location text.
    - The form shows Display name and Bio, with "Save profile changes" on the right.
  - The page has one `main`, one `h1`, and the `h2` "identity" heading.
  - The console is clean.
- [x] **Step 2 - Behaviour, responsive and dark-mode pass** - Check that behaviour is unchanged, then check the layout at 390px, `md` and `xl` widths in light and dark mode. Fix any problem with semantic tokens or component props only.

  *Done when:*
  - **Save:**
    - Changing the display name and saving shows "Profile saved." and updates the header name.
    - Typing without saving leaves the header unchanged.
    - Reloading shows the saved values.
    - Restore the original name and bio afterwards.
  - **Validation:** an empty display name shows its field error. With the backend stopped, Save shows the unexpected-error alert. Restart the backend afterwards.
  - **Copy:** Copy shows "Link copied." (or the fallback message).
  - **States:** loading and the load-error state render as before.
  - **Empty criteria:** a partner with no tags shows "All property types", and one with no location shows "Not set (all locations)". Check with an existing partner's criteria where possible. Otherwise, change one partner's criteria through `/partners` as the operator and restore them afterwards.
  - **Access:** an investor and the operator opening `/profile` are still redirected to `/`.
  - **Layout:**
    - Below `sm` the header stacks; from `md` the form has 2 columns with Bio full width.
    - Nothing scrolls sideways at 390px.
    - A contrast scan finds no text below AA (4.5:1) in either mode, including the avatar initials and the badges.
  - The colour grep (`grep -rnE "bg-white|text-black|(bg|text|border|ring)-(red|green|amber|yellow|blue|emerald|zinc|slate|gray|teal)-[0-9]" frontend/app`) returns nothing.
  - `npm run build` and `docker compose exec backend pytest` pass.

## Files / areas

- `frontend/app/pages/profile.vue`: the template, plus one saved-name ref in the script

## Data / contracts

- **No API, route or data changes.** The page uses the existing `GET /me/partner-profile` (`MyPartnerProfileOut`: `slug`, `display_name`, `bio`, `criteria`) and `PATCH /me/partner-profile` (`display_name`, `bio`).
- **Validation:** unchanged. 422 maps to the field messages, and anything else shows `UNEXPECTED_ERROR`.
- **Access:** unchanged. The auth middleware sends non-partners away from `/profile`, and the backend enforces the partner role on `/me/partner-profile`.
- **User text:** the display name, bio, tags, location and slug render through interpolation or component props. No `v-html`.

## Testing

There is no frontend test runner, and this feature is a template change with no new logic. Evidence:
- `npm run build`
- the Chrome checks in each step's Done when (partner at 3 widths in both modes; save, validation, copy and error states; investor and operator redirects)
- a contrast scan
- the colour grep

Backend `pytest` must keep passing, as a check that no backend files changed. Report exactly what ran.

## Notes for the AI

- **Headings:** `h1` "My profile", then the `h2` name. Specialisms and the form use labels and `dt`, not extra headings, so the heading outline stays simple.
- **Live regions:** keep the copy and save status elements always rendered, and change only their text (F-06 / F-09 rule).
- **Saved vs typed name:** the header name and avatar must not follow the input while typing. Use a separate ref set from the load and save responses.
- **Width:** the page keeps `max-w-6xl`, like all signed-in pages since the full-width fix.
- **Real data:** don't edit real partner data except where a check above says to, and restore it afterwards.
- **Proportionality:** this is one template change. Add no new component, composable, dependency or config.


<!-- blueprint:completion {"schemaVersion":2,"specBytes":9339,"specSha256":"4b47cf15263ef7e0f0ee301545269266533762800220902cabd80f127b39e461","branch":"refs/heads/feature/profile-page-layout","head":"655b1aa482c83bd38ddfbf9f2e965ee6621467fa","baseRef":"refs/heads/main","baseCommit":"655b1aa482c83bd38ddfbf9f2e965ee6621467fa","sourceTree":"8e7286e7f77c1d46285917c3e47fe9f469755f65","landing":"local-merge","absentOptional":[]} -->

## Try it now

Run or do:

With the stack running (`docker compose up --build`), sign in as `partner@example.com` and choose **My profile** from the account menu at the bottom left of the sidebar. Change the display name without saving, then save it (and change it back afterwards).

Expected:

One identity card: initials, the display name with a Partner badge, the landing link with Copy; Property types and Location below; then Display name and Bio with "Save profile changes" on the right. The header keeps the old name while you type and updates to the new one, with "Profile saved.", after you save.

This proves:

The partner profile page follows the settings mockup's identity section using only existing profile data, and its save behaviour is unchanged.
