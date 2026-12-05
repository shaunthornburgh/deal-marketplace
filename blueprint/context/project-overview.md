# Deal Marketplace - Project Overview

<!-- blueprint:source-hash f081e7895210dfa3850648666fa2ee1a6518e75b99c99848d1907d80f546e729 -->

> Invite-only marketplace where an operator publishes analysed UK commercial and mixed-use property deals, partners sell them to their own investors with automatic attribution, and investors reserve deals with a 72-hour Stripe deposit.

## Problem

UK commercial and mixed-use deals are hard for investors to access consistently, and sourcers struggle to monetise their networks. The operator already sources and analyses deals through an internal scout-api. This platform turns that output into a private marketplace with clear, automatic fee attribution.

## Users

| Role | Count | Needs |
| --- | --- | --- |
| **Operator** | 1 | Publish/import deals, trigger re-analysis, sell direct (2% fee), manage platform |
| **Partner (sourcer)** | low dozens | Specialise by property-type tags + geography, own landing page `/s/{slug}`, invite tools, recommend/send deals, earn 1% on attributed sales |
| **Investor** | low hundreds | Invite-only. Browse deals matching their partner's criteria (all deals if invited by the operator), reserve with a deposit |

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
8. **Stripe deposit** - pay deposit to reserve, webhook handling, release on expiry.
9. **Partner invite tools** - personal invite link, QR code (view + download), share sheet, basic invite activity.
10. **Partner recommend / send deal** - recommend to linked investors; emailed personalised link to non-users, with attribution.
11. **Operator direct share** - operator shares/sells any deal directly; 2% fee recorded.
12. **Sourcer dashboard** - referred buyers, attributed deals, fee-share summary, invite section.
13. **Re-analysis workflow** - operator updates price, deal marked "Needs re-analysis", job sent to scout-api, updated analysis stored.
14. **Operator publish flow** - push or import a qualified deal from the sourcing side.

### Post-MVP

15. **Full purchase flow** - complete Stripe payment and mark Sold.
16. **Email notifications** - reservation expiry, new matching deals, recommended deals.
17. **Sourcer-uploaded deals** - sourcers propose their own candidates.

## Data model

Derived from plan section 4. Money is stored as integer pence. Field-level details are confirmed per feature in `/feature`.

### User

- `id` (uuid), `email` (unique), `name` (str)
- `role` (enum: `operator` | `partner` | `investor`)
- `invite_status` (enum: `invited` | `active`), `invited_by_id` (fk User, nullable)
- `created_at` (timestamp)
- 1:1 optional `PartnerProfile` when `role = partner`

### PartnerProfile

- `user_id` (fk User, unique)
- `slug` (str, unique) - drives `/s/{slug}`
- `invite_code` (str, unique) - personal invite link / QR target
- `property_type_tags` (list of str)
- `outcodes` (list of str), `centre_lat` / `centre_lng` (float, nullable), `radius_km` (number, nullable), `uk_wide` (bool)

> Locked by feature 4: visibility matching uses these fields against Deal tags and location.

### Deal

- `id` (uuid), `title` (str), `price_pence` (int), `yield_pct` (decimal)
- `photos` (list of URLs), `analysis_summary` (text) - current analysis
- `status` (enum: `available` | `reserved` | `sold`; plus a "needs re-analysis" flag from feature 13)
- `property_type_tags` (list of str)
- `outcode` (str), `lat` / `lng` (float)
- `source_reference` (str) - id in scout-api / sourcing side
- `created_at`, `updated_at`

> Status machine: Available -> Reserved -> Sold, or Reserved -> Available on release/expiry. Locked by feature 5.

### Reservation

- `id`, `deal_id` (fk Deal), `investor_id` (fk User)
- `deposit_status` (enum, e.g. `pending` | `paid` | `released`)
- `stripe_payment_intent_id` (str)
- `expires_at` (timestamp, created + 72h), `created_at`
- At most one active reservation per deal.

### Attribution

- Partner <-> investor: `partner_id` (fk User), `investor_id` (fk User), `source` (landing page | invite | recommend/send), `created_at`
- Partner <-> deal sale: `partner_id`, `deal_id`, `investor_id`
- Attributed sale -> 1% partner fee; no partner -> operator direct 2% fee.

> TODO: plan does not say whether investor attribution is first-touch, last-touch, or permanent.

### InviteActivity / Recommendation

- `partner_id` (fk User), `deal_id` (fk Deal, nullable), `recipient_user_id` (fk User, nullable) or `recipient_email` (str)
- `kind` (invite link | QR | share | recommend | send), `created_at`

### FeeRecord

- `deal_id` (fk Deal), `payee` (operator | partner `user_id`)
- `rate` (2% operator direct | 1% partner), `amount_pence` (int), `created_at`

### AnalysisVersion

- `deal_id` (fk Deal), `price_pence` (int) at time of request
- `status` (requested | completed), `result` (json/text from scout-api), `created_at`

## Tech stack

- **Nuxt 4 + Nuxt UI v4** (`frontend/`, `@nuxt/ui`) - UI with Nuxt UI components (adopted in feature 6; app shell and layouts in feature 7); talks to the backend over HTTP via `NUXT_PUBLIC_API_BASE`
- **FastAPI + SQLAlchemy 2.0 async** (`backend/`) - API, auth, visibility rules, fees, webhooks
- **PostgreSQL 16** - primary database (Alembic migrations)
- **Stripe** - reservation deposits now, full purchase post-MVP
- **scout-api** (existing, internal) - re-analysis jobs and deal data only
- **Docker Compose** - local dev stack
- **Auth** - invite-only. > TODO: custom or library not decided.

## Monetization

Success fees on closed deals only. Operator direct sale: 2% of deal price. Partner-attributed buyer: 1% of deal price to the partner. No subscription or listing fees in the MVP.

## UI/UX

Clean, professional, investor-focused. Light theme by default with a dark-mode toggle, lots of white space. Mobile-friendly for QR sharing at networking events.

- **Visual direction (feature 7):** layout from the Stitch mockups in `blueprint/reference/` (`listings.html`, `appraisal.html`, `settings.html`); font and look from jv-hub; colours primary teal and neutral slate. Light theme by default with a colour-mode toggle for dark mode. Mockup content with no backing data (BMV, views/enquiries, compliance, appraisal financials, comparables, payouts, notification preferences, 2FA, account deactivation) is not built.
- App shell - left sidebar + sticky top bar; profile link in the account menu (feature 7)
- Partner profile page - identity and partner-profile fields only (7d; `settings.html` identity section)
- Deal catalogue - deal cards with price, yield, KPIs, and status badges; filters
- Deal detail / investor appraisal - scannable key metrics and a prominent "Reserve for 72 hours" CTA
- `/s/{slug}` - partner landing page, personal but on-brand; sets attribution cookie
- Partner dashboard - invite tools (link, QR, share) and recommended deals first, plus referred buyers and fee summary
- Operator screens - deal management, direct share, re-analysis, publish/import

> TODO: route paths other than `/s/{slug}` are not named in the plans.

## Deployment

- Local: Docker Compose (Postgres + FastAPI + Nuxt).
- Backend health check: `GET /health`.
- Database: managed Postgres in production.
- No workers or cron for MVP; reservation expiry checked on access (a simple scheduled task may come later).

> TODO: production host, build/start commands, and env vars are not chosen yet.

## Open questions

> Resolve in the plans, then re-run `/overview`.

- **Feature 7 still points at `prototypes/`:** the build-plan line says the Stitch mockups are in `prototypes/`, but they now live in `blueprint/reference/` (as 7a-7c say).
- **Appraisal data:** the appraisal mockup shows financials and comparables the Deal model lacks. 7c uses existing fields only; richer analysis may arrive with re-analysis (feature 13).
- **Feature 1 includes scaffolding**, which is already done. Consider narrowing it to "Auth skeleton".
- **"Public list" in feature 2** conflicts with invite-only access. Presumably means visible to signed-in users.
- **Fees vs Sold status:** features 11 and 12 record and summarise fees, but marking a deal Sold only arrives with post-MVP feature 15. What triggers a FeeRecord in the MVP (operator marking a deal sold manually)?
- **Plan section 1 says investors can "buy outright"**, but the full purchase flow is post-MVP.
- **Re-analysis is a "job" to scout-api** with no workers in MVP. Sync call, or async with a callback/poll? scout-api contract is not described.
- **Attribution rules**: which partner wins if an investor touches several partners, and does the attribution cookie expire?
- **Operator-invited investors** see all deals; can a partner later be attributed to them?
- **Deposit amount** and whether it is refunded on release/expiry are not specified.
- **Feature 10 sends email**, but no email provider is in the stack.
- **Photo storage** (where uploaded deal photos live) is not specified.
