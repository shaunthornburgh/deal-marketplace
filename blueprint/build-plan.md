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

- [ ] 1. **Project scaffolding & auth skeleton** — FastAPI + Nuxt Docker setup, basic user model, invite-only signup
- [ ] 2. **Deal model & catalogue** — Deal CRUD (operator), public list + detail with filters
- [ ] 3. **Sourcer attribution** — Referral codes, landing pages `/s/{slug}`, cookie + account linking
- [ ] 4. **Partner visibility rules** — Partner tags + geography, deal tags, server-side filtering
- [ ] 5. **Reservation lock** — 72-hour exclusive window, status machine, countdown
- [ ] 6. **Stripe deposit** — Pay deposit to reserve, webhook handling, release on expiry
- [ ] 7. **Partner invite tools** — Personal invite link, QR code (view + download), one-tap share sheet, basic invite activity
- [ ] 8. **Partner recommend / send deal** — Recommend to linked investors; send personalised link (email) to non-users with attribution
- [ ] 9. **Operator direct share** — Operator can share/sell any deal directly (2% fee recorded)
- [ ] 10. **Sourcer dashboard** — Referred buyers, attributed deals, fee-share summary + invite section
- [ ] 11. **Re-analysis workflow** — Operator updates price, marks “Needs re-analysis”, pushes to scout-api, receives updated analysis
- [ ] 12. **Operator publish flow** — Push or import a qualified deal from the sourcing side

## Post-MVP

- [ ] 13. **Full purchase flow** — Complete Stripe payment and mark Sold
- [ ] 14. **Email notifications** — Reservation expiry, new deals matching specialisation, recommended deals
- [ ] 15. **Sourcer-uploaded deals** — Let sourcers propose their own candidates
