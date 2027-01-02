# Build Plan

List the features that make up your project, high level and in rough build order.
Keep each item to one line; the details come later in `/feature`.

Plain bullets are fine. When both planning docs are ready, run `/overview`.
It adds tracking numbers and checkboxes to your feature list before generating
the project overview.

Run `/feature` to spec the next unchecked item, or `/feature 2` to pick one.
Keep completed items checked and append new features as the project grows.
Do not renumber completed features; their archived specs refer to those IDs.

Scaffolding the app and prototyping its look are pre-build steps, not features.
Start with your first real slice of functionality.

## Your features

## MVP

- [x] 1. **Project scaffolding & auth skeleton** — FastAPI + Nuxt Docker setup, basic user model, invite-only signup
- [x] 2. **Deal model & catalogue** — Deal CRUD (operator), public list + detail with filters
- [x] 3. **Sourcer attribution** — Referral codes, landing pages `/s/{slug}`, cookie + account linking
- [x] 4. **Partner visibility rules** — Partner tags + geography, deal tags, server-side filtering
- [x] 5. **Reservation lock** — 72-hour exclusive window, status machine, countdown
- [x] 6. **Adopt Nuxt UI** — Switch frontend to `@nuxt/ui` v4: add the module + CSS entry, wrap the app in `UApp`, and convert existing pages and components from raw Tailwind markup to Nuxt UI components
- [x] 7. **App shell & page layouts** — Implement left sidebar + sticky top bar shell, deal listing cards with KPIs, and investor appraisal layout from the Stitch mockups in `prototypes/`. Use primary teal and neutral slate, and match the fonts, dark mode and Nuxt UI look-and-feel of https://github.com/shaunthornburgh/jv-hub (see `frontend/app/app.vue` and `frontend/app/app.config.ts`)
  - [x] 7a. **Theme & app shell** — primary teal and neutral slate colours with the jv-hub font, light default with a colour-mode toggle, left sidebar + sticky top bar with role-based navigation (mockup: `blueprint/reference/listings.html`)
  - [x] 7b. **Deal listing cards** — Catalogue cards with KPIs from real deal data, laid out like `blueprint/reference/listings.html`
  - [x] 7c. **Investor appraisal layout** — Deal detail laid out like `blueprint/reference/appraisal.html`, using real deal data only
  - [x] 7d. **Profile page layout** — Update the partner profile page (`/profile`) to follow the identity section of `blueprint/reference/settings.html`, using only existing data (name, tags, area, link) in the teal/slate theme and shell. Partners only; investors and the operator keep their current routes. No compliance, payouts, notifications, 2FA or deactivate sections
- [x] 18. **Property types update** — Replace the seven starting property types (retail, office, industrial, mixed-use, leisure, hospitality, land) with Consented Sites, Permitted Development, Short Leases and Residential Blocks. Clear old-type tags from existing deals and partner criteria; don't map old types to new ones
- [x] 19. **Partner investor list** — Partners see the investors linked to them and edit each investor’s requirements (property types, locations as outcodes or postcode areas, each outcode with an optional radius). Requirements narrow what that investor sees within the partner’s criteria (updates feature 4’s visibility rules). Investors can view their own requirements but not edit them
- [x] 8. **Stripe deposit** — Pay deposit to reserve, webhook handling, release on expiry
- [x] 9. **Partner invite tools** — Personal invite link, QR code (view + download), one-tap share sheet, basic invite activity
- [x] 10. **Partner recommend / send deal** — Recommend to linked investors; send personalised link (email) to non-users with attribution
- [ ] 11. **Operator direct share** — Operator can share/sell any deal directly (2% fee recorded)
- [x] 12. **Sourcer dashboard** — Referred buyers, attributed deals, fee-share summary + invite section
- [x] 13. **Agent publish flow** — Authenticated endpoint so agents can push a qualified deal into the marketplace (same data they currently send to Trello). Creates the deal with title, price, types, location, photos and analysis summary. Operator can still create deals manually.
- [x] 14. **PD subtypes** — Keep permitted-development as the parent property type. Add a subtype field with values shops-with-uppers, office-blocks and other-class-e. Update the deals model, schemas, validation, filters, partner criteria, investor requirements and frontend so scouts and users can set/filter by subtype. Migrate existing permitted-development deals (default subtype or leave null).
- [ ] 15. **Re-analysis workflow** — Operator updates price, marks “Needs re-analysis”, pushes to scout-api, receives updated analysis
- [ ] 16. **Operator publish flow** — Push or import a qualified deal from the sourcing side
- [x] 17. **Structured multi-scenario analysis** — Store and display analyst-produced scenario analysis (refurb and sell, planning gain and sell, develop and keep, etc.). Add `analysis` JSONB column on deals. Agent publish and re-analysis accept/return the structured analysis object. Deal detail / investor appraisal UI shows scenario tabs or cards with metrics, inputs, assumptions, risks and comps. Keep `analysis_summary` as fallback. No interactive sliders yet.
- [x] 20. **Analysis narrative & PDF** — Extend the structured analysis with narrative, exit_logic and methodology fields per scenario (plus optional top-level notes). Deal page renders the prose under the scenario metrics. Marketplace generates a downloadable PDF on demand from the structured analysis + narrative. Agents populate the new fields; no agent-side PDF generation.

## Post-MVP

- [ ] 21. **Full purchase flow** — Complete Stripe payment and mark Sold
- [ ] 22. **Email notifications** — Reservation expiry, new deals matching specialisation, recommended deals
- [ ] 23. **Sourcer-uploaded deals** — Let sourcers propose their own candidates