# Deal Marketplace - Project Overview

<!-- blueprint:source-hash 0043d20d0fbf12cc49ecdd73ff72b4eabc107a4d955249bb38b6679d642f00d6 -->

> Invite-only marketplace where an operator publishes analysed UK development and residential property deals, partners sell them to their own investors with automatic attribution, and investors reserve deals with a 72-hour Stripe deposit.

## Problem

UK development and residential deals (consented sites, permitted development, short leases, residential blocks) are hard for investors to access consistently, and sourcers struggle to monetise their networks. The operator already sources and analyses deals through an internal scout-api. This platform turns that output into a private marketplace with clear, automatic fee attribution.

## Users

| Role | Count | Needs |
| --- | --- | --- |
| **Operator** | 1 | Publish/import deals, trigger re-analysis, sell direct (2% fee), manage platform |
| **Partner (sourcer)** | low dozens | Specialise by property-type tags + geography, own landing page `/s/{slug}`, invite tools, see linked investors and set each one's requirements, recommend/send deals, earn 1% on attributed sales |
| **Investor** | low hundreds | Invite-only. Browse deals matching their partner's criteria narrowed by their own requirements (all deals if invited by the operator), reserve with a deposit. View their requirements; only their partner edits them |

All access is invite-only; there is no anonymous or self-serve tier.

## Usage model

- Scale: low dozens of partners, low hundreds of investors, tens of active deals at a time.
- Internet-facing but invite-only. Users are trusted (invited), not adversarial.
- Single operator, multi-partner; not multi-tenant SaaS.
- No compliance or audit requirements beyond normal commercial data handling.
- Explicit MVP non-requirements: public self-serve signup, full purchase flow, sourcer-uploaded deals, advanced email automation.

## Features

### MVP

1. **Project scaffolding & auth skeleton** - basic user model with roles and invite-only signup (Docker scaffold already exists).
2. **Deal model & catalogue** - operator deal CRUD; list + detail pages with filters.
3. **Sourcer attribution** - referral codes, partner landing pages `/s/{slug}`, attribution cookie, linking investor accounts to partners.
4. **Partner visibility rules** - partner tags + geography vs deal tags/location, filtered server-side.
5. **Reservation lock** - 72-hour exclusive window, deal status machine, countdown. **Headline feature with 8.**
6. **Adopt Nuxt UI** - switch the frontend to `@nuxt/ui` v4: module + CSS entry, `UApp`, pages and components converted to Nuxt UI components.
7. **App shell & page layouts** - restyle to the reference repo `shaunthornburgh/jv-hub` (its font and look, with primary teal and neutral slate) and the Stitch mockups in `blueprint/reference/`, using real data only. Split into:
   - **7a. Theme & app shell** - primary teal and neutral slate with the jv-hub font, light default with a colour-mode toggle, left sidebar + sticky top bar with role-based navigation.
   - **7b. Deal listing cards** - catalogue cards with KPIs from real deal data (`listings.html`).
   - **7c. Investor appraisal layout** - deal detail laid out like `appraisal.html`, real deal data only.
   - **7d. Profile page layout** - partner `/profile` page following `settings.html`'s identity section, existing data only (name, tags, area, link). Partners only.
18. **Property types update** - replace the seven starting types (retail, office, industrial, mixed-use, leisure, hospitality, land) with Consented Sites, Permitted Development, Short Leases and Residential Blocks. Existing deal tags and partner criteria using the old types are cleared, not mapped.
19. **Partner investor list** - partners see their linked investors and edit each one's requirements (property types, locations as outcodes or postcode areas, each outcode with an optional radius). Requirements narrow what that investor sees within the partner's criteria (extends feature 4). Investors view their own requirements, read-only.
8. **Stripe deposit** - pay deposit to reserve, webhook handling, release on expiry.
9. **Partner invite tools** - personal invite link, QR code (view + download), share sheet, basic invite activity.
10. **Partner recommend / send deal** - recommend to linked investors; emailed personalised link to non-users, with attribution.
11. **Operator direct share** - operator shares/sells any deal directly; 2% fee recorded.
12. **Sourcer dashboard** - referred buyers, attributed deals, fee-share summary, invite section. Built before feature 11 without the fee-share summary, which arrives with feature 11's fee records.
13. **Agent publish flow** - the Grok bot agents that publish to Trello today push qualified deals in through an endpoint authenticated by a shared API key in a request header. The payload matches the Trello card: title, price, property types, location/outcode, photo URLs, analysis summary and source reference. Photo URLs are downloaded into the app's photo storage; yield is optional and left empty when not sent. The operator can still create deals manually.
14. **PD subtypes** - Permitted Development stays the parent property type and gains a subtype: `shops-with-uppers`, `office-blocks` or `other-class-e`. Deals, schemas, validation, filters, partner criteria, investor requirements and the frontend all support setting and filtering by subtype, and existing PD deals are migrated (a default subtype or left empty; see Open questions).
15. **Re-analysis workflow** - operator updates price, deal marked "Needs re-analysis", job sent to scout-api, updated analysis stored.
16. **Operator publish flow** - a later operator import of deals from scout-api, separate from the agent push in 13.
17. **Structured multi-scenario analysis** - store and show analyst-produced scenarios (refurb and sell, planning gain and sell, develop and keep, etc.) in a new `analysis` jsonb field on deals. The agent push (13) and re-analysis (15) accept and return the structured object. Deal detail / investor appraisal shows scenario tabs or cards with metrics, inputs, assumptions, risks and comps. `analysis_summary` stays as the fallback. No interactive sliders yet.

### Post-MVP

21. **Full purchase flow** - complete Stripe payment and mark Sold.
22. **Email notifications** - reservation expiry, new matching deals, recommended deals (the email to a linked investor on Recommend shipped early, in feature 10).
23. **Sourcer-uploaded deals** - sourcers propose their own candidates.

> Renumbered 2026-12-08: re-analysis was 13, operator publish was 14, and post-MVP 21-23 were 15-17. Renumbered 2026-12-20: PD subtypes became 14, so re-analysis is now 15 and operator publish 16. Added 2027-01-02: ID 17 is now structured analysis; the earlier 17 (sourcer-uploaded deals, now 23) was never built or archived. Archived specs use the numbers current when they were written.

## Data model

Derived from plan section 4. Money is stored as integer pence. Field-level details are confirmed per feature in `/feature`.

**Property types** (starting list, from feature 18): Consented Sites, Permitted Development, Short Leases, Residential Blocks. Deal tags, partner criteria and investor requirements all use this one list.

**PD subtypes** (feature 14): Permitted Development has the subtypes `shops-with-uppers`, `office-blocks` and `other-class-e`. A subtype only applies when the item is tagged Permitted Development; the other three types have none.

### User

- `id` (uuid), `email` (unique), `name` (str)
- `role` (enum: `operator` | `partner` | `investor`)
- `invite_status` (enum: `invited` | `active`), `invited_by_id` (fk User, nullable)
- `created_at` (timestamp)
- 1:1 optional `PartnerProfile` when `role = partner`

### PartnerProfile

- `user_id` (fk User, unique)
- `slug` (str, unique) - drives `/s/{slug}`; the personal invite link and QR target is `/s/{slug}?via=<channel>`
- `property_type_tags` (list of str)
- `locations` (jsonb list of `{code, radius_km}`: an outcode such as `M1`, optionally with a radius in km, or a postcode area such as `M`), `uk_wide` (bool). Radii use bundled outcode positions (`backend/app/data/outcodes.csv`)
- `pd_subtypes` (list of str; feature 14): narrows Permitted Development to these subtypes; empty means every subtype, and it needs PD among the types. A PD deal without a subtype matches anyone covering PD

> Locked by feature 4: visibility matching uses these fields against Deal tags and location. Feature 19 narrows it further by the investor's requirements.

### Deal

- `id` (uuid), `title` (str), `price_pence` (int), `yield_pct` (decimal; nullable for agent-pushed deals from feature 13, which may omit it)
- `photos` (list of URLs), `analysis_summary` (text) - current analysis; the plain-text fallback once feature 17 lands
- `analysis` (jsonb, nullable; feature 17): structured analysis with a list of scenarios (e.g. refurb and sell, planning gain and sell, develop and keep), each with metrics, inputs, assumptions, risks and comps. Set by the agent push and re-analysis
- `status` (enum: `available` | `reserved` | `sold`; plus a "needs re-analysis" flag from feature 15)
- `property_type_tags` (list of str)
- `outcode` (str); no coordinates
- `source_reference` (str) - id in scout-api / sourcing side; agent-pushed deals (feature 13) send it in the payload; unique among agent deals
- `pd_subtype` (str, nullable; feature 14): one PD subtype, only when tagged Permitted Development (DB check). Required when the operator saves a PD deal; optional on agent pushes; PD deals from before feature 14 have none until next edited
- `origin` (enum: `manual` | `agent`, default `manual`) - from feature 13
- `created_by_id` (fk User; null only for `agent` deals)
- `created_at`, `updated_at`

> Status machine: Available -> Reserved -> Sold, or Reserved -> Available on release/expiry. Locked by feature 5.

### Reservation

- `id`, `deal_id` (fk Deal), `investor_id` (fk User)
- `status` (enum: `pending` | `active` | `expired` | `cancelled` | `released` | `completed` | `abandoned`)
- `deposit_status` (enum: `pending` | `held` | `captured` | `released`; null for pre-deposit rows)
- `stripe_checkout_session_id`, `stripe_payment_intent_id` (str, unique)
- `expires_at` (pending: created + 35 min; active: hold confirmed + 72h), `created_at`, `ended_at`
- At most one pending-or-active reservation per deal and per investor.

> Deposit (feature 8): fixed £1,000 card hold via Stripe Checkout, captured on sale and voided on cancel, release or expiry. The webhook confirms the hold and starts the 72-hour window.

### Attribution

- Partner <-> investor: `partner_id` (fk User), `investor_id` (fk User), `source` (landing page | invite | recommend/send), `created_at`
- Partner <-> deal sale: `partner_id`, `deal_id`, `investor_id`
- Attributed sale -> 1% partner fee; no partner -> operator direct 2% fee.

> TODO: plan does not say whether investor attribution is first-touch, last-touch, or permanent.

### InvestorRequirements (feature 19)

- `investor_id` (fk User, unique) - only investors linked to a partner (via Attribution)
- `property_type_tags` (list of str, from the property types list)
- `pd_subtypes` (list of str; feature 14): narrows Permitted Development the same way as the partner's criteria
- `locations`: the same entry list and matching rules as PartnerProfile (empty = any location)
- Editable only by the investor's owning partner; read-only to the investor.
- Visibility: an investor sees deals that match their partner's criteria **and** their own requirements. Operator-invited investors have no partner and no requirements, and still see all deals.

> TODO: exact fields and the meaning of empty requirements are confirmed in `/feature 19` (see Open questions).

### LandingVisit (feature 9)

- `partner_id` (fk User), `channel` (enum `invite_channel`: `link` | `qr` | `share` | `direct`), `created_at`
- One row per first-touch anonymous visit to `/s/{slug}`; `AccessRequest.channel` (same enum, nullable = direct) records the channel of each request.
- Together they feed the partner's invite funnel (visits, requests, joined) by channel.

### DealRecommendation (feature 10)

- Table `deal_recommendations`: `partner_id` (fk User), `deal_id` (fk Deal), `kind` (`recommend` | `send`), `investor_id` (fk User, nullable), `recipient_email` (str, nullable), `invite_id` (fk Invite, nullable), `note` (text, up to 500 chars), `created_at`
- One per investor per deal (unique `deal_id, investor_id`). `recommend` targets a linked investor who can see the deal; `send` emails a non-user an investor invite naming the deal (`Invite.deal_id`), and gets `investor_id` when it is accepted (attribution source `recommend_send`).
- Investors see their recommendations in-app (a "Recommended for you" section and a badge) and get an email on Recommend that names the deal, quotes the note and links to it. Invite link, QR and share activity lives in `landing_visits`.

### FeeRecord

- `deal_id` (fk Deal), `payee` (operator | partner `user_id`)
- `rate` (2% operator direct | 1% partner), `amount_pence` (int), `created_at`

### AnalysisVersion

- `deal_id` (fk Deal), `price_pence` (int) at time of request
- `status` (requested | completed), `result` (json/text from scout-api; the structured `analysis` object from feature 17), `created_at`

## Tech stack

- **Nuxt 4 + Nuxt UI v4** (`frontend/`, `@nuxt/ui`) - UI with Nuxt UI components (adopted in feature 6; app shell and layouts in feature 7); talks to the backend over HTTP via `NUXT_PUBLIC_API_BASE`
- **FastAPI + SQLAlchemy 2.0 async** (`backend/`) - API, auth, visibility rules, fees, webhooks
- **PostgreSQL 16** - primary database (Alembic migrations)
- **Stripe** - reservation deposits now, full purchase post-MVP
- **scout-api** (existing, internal) - re-analysis jobs and deal data only
- **Grok bot agents** (feature 13) - `POST /agent/deals` with the shared key in `X-API-Key` (`AGENT_API_KEY`); creates an available deal, downloads its photo URLs, and answers 409 for a repeated `source_reference`
- **Docker Compose** - local dev stack
- **Auth** - invite-only. > TODO: custom or library not decided.

## Monetization

Success fees on closed deals only. Operator direct sale: 2% of deal price. Partner-attributed buyer: 1% of deal price to the partner. No subscription or listing fees in the MVP.

## UI/UX

Clean, professional, investor-focused. Light theme by default with a dark-mode toggle, lots of white space. Mobile-friendly for QR sharing at networking events.

- **Visual direction (feature 7):** layout from the Stitch mockups in `blueprint/reference/` (`listings.html`, `appraisal.html`, `settings.html`); font and look from jv-hub; colours primary teal and neutral slate. Light theme by default with a colour-mode toggle for dark mode. Mockup content with no backing data (BMV, views/enquiries, compliance, payouts, notification preferences, 2FA, account deactivation) is not built. Appraisal financials and comparables arrive with the structured analysis in feature 17.
- App shell - left sidebar + sticky top bar; profile link in the account menu (feature 7)
- Partner profile page - identity and partner-profile fields only (7d; `settings.html` identity section)
- Partner investor list - linked investors with editable requirements (19); investors see their own requirements read-only
- Deal catalogue - deal cards with price, yield, KPIs, and status badges; filters
- Deal detail / investor appraisal - scannable key metrics and a prominent "Reserve for 72 hours" CTA; scenario tabs or cards from the structured analysis (17), falling back to `analysis_summary`
- `/s/{slug}` - partner landing page, personal but on-brand; sets attribution cookie
- Partner dashboard (the partner's home page, feature 12) - invite tools (link, QR, share) and recommended deals first, plus referred buyers and attributed deals; the fee summary waits for feature 11
- Operator screens - deal management, direct share, re-analysis, publish/import

> TODO: the exact scenario object (field names, types, units, required parts, allowed scenario kinds) is not defined in the plans; settle it in `/feature 17`.

> TODO: route paths other than `/s/{slug}` are not named in the plans.

## Deployment

- Local: Docker Compose (Postgres + FastAPI + Nuxt).
- Backend health check: `GET /health`.
- Database: managed Postgres in production.
- No workers or cron for MVP; reservation expiry checked on access (a simple scheduled task may come later).

> TODO: production host, build/start commands, and env vars are not chosen yet.

## Open questions

> Resolve in the plans, then re-run `/overview`.

- **Empty investor requirements:** does an investor with no requirements set see all of their partner's matches (no narrowing), or nothing?
- **Build order IDs:** features 18 and 19 are built after 7 and before 8. Their numbers are new IDs, not their position.
- **Feature 7 still points at `prototypes/`:** the build-plan line says the Stitch mockups are in `prototypes/`, but they now live in `blueprint/reference/` (as 7a-7c say).
- **Appraisal data:** 7c used existing fields only. Financials and comparables now come from feature 17's structured analysis.
- **Feature 1 includes scaffolding**, which is already done. Consider narrowing it to "Auth skeleton".
- **"Public list" in feature 2** conflicts with invite-only access. Presumably means visible to signed-in users.
- **Fees vs Sold status:** features 11 and 12 record and summarise fees, but marking a deal Sold only arrives with post-MVP feature 21. What triggers a FeeRecord in the MVP (operator marking a deal sold manually)?
- **Plan section 1 says investors can "buy outright"**, but the full purchase flow is post-MVP.
- **Re-analysis is a "job" to scout-api** with no workers in MVP. Sync call, or async with a callback/poll? scout-api contract is not described.
- **Attribution rules**: which partner wins if an investor touches several partners, and does the attribution cookie expire?
- **Operator-invited investors** see all deals; can a partner later be attributed to them?
- **Photo storage** (where uploaded deal photos live) is not specified.
- **PD subtypes (feature 14) are only in the build plan.** `project-plan.md` sections 3 and 4 don't mention them yet; the decisions made in `/feature 14` (2026-12-20) are recorded in the data model above.
- **Structured analysis (feature 17) is only in the build plan.** `project-plan.md` sections 3 and 4 still describe only an analysis summary and "Analysis versions".
- **Scenario shape:** the plans name the parts of a scenario (metrics, inputs, assumptions, risks, comps) but not its fields, units or which parts are required. Who supplies it (agents, scout-api) defines the contract.
- **Build order 15 before 17:** 17 says re-analysis returns the structured object, but re-analysis (15) is built first. Does 15 store plain text and 17 extend it, or should 17 move before 15?
- **Which viewers see the full analysis:** every signed-in viewer of the deal, or only some roles?
- **Existing deals:** do they stay on `analysis_summary` only, or is anything backfilled?
