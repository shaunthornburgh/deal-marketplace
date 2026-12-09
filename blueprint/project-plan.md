# Project Plan

> One of the two planning docs you provide. Use as much detail as the project
> needs, including rationale, constraints, examples, edge cases, and explicit
> exclusions that should guide later feature work. Draft it directly, develop it
> through any AI conversation, or optionally run `/discovery` for a guided deep
> planning session. The content is always yours to direct. When it is filled in,
> run `/overview` to generate the project overview from this plus `build-plan.md`.

## 1. Problem - What problem are we solving?

UK development and residential property deals (consented sites, permitted development, short leases and residential blocks) are hard for investors to access consistently, and sourcers struggle to monetise their networks. The operator already sources and analyses deals (via an existing internal scout-api). This platform turns that into a private marketplace: the operator publishes analysed deals, partners (sourcers) sell them to their own investors (earning 1%), and the operator can also sell direct (earning 2%). Investors get an invite-only place to browse matching deals, reserve them with a deposit for a 72-hour exclusive window, or buy outright. Attribution is automatic so fee shares are clear.

## 2. Users - Who is this for?

- **Operator** (single primary user): sources deals, publishes them, triggers re-analysis, sells direct, manages the platform.
- **Partners / Sourcers**: specialise by property type and geography, get their own landing page and invite tools, see the investors linked to them and set each one's requirements, recommend/send deals, earn 1% on attributed sales.
- **Investors**: invite-only, browse deals that match their partner’s criteria narrowed by their own requirements (or all deals if invited by the operator), reserve or purchase. They can view their requirements but only their partner can edit them.

## 3. Features - What does the MVP need?

- Invite-only auth and user roles (operator, partner, investor)
- Deal catalogue with filters; partners only see matching deals (property-type tags + geography)
- Partner landing pages (`/s/{slug}`) with attribution cookies
- Partner investor list: partners see their linked investors and edit each investor’s requirements (property types, locations as outcodes or postcode areas, each outcode with an optional radius); requirements narrow what that investor sees, within the partner’s criteria
- Partner invite tools (personal link, QR code, share) and recommend/send deal (to existing investors or new people via email)
- Operator can share/sell any deal directly (2% fee)
- 72-hour reservation lock with Stripe deposit; status machine (Available → Reserved → Sold/Released)
  - Deposit: a fixed £1,000 card hold placed through Stripe Checkout. Captured when the deal is sold; voided on cancel, release or expiry (no refunds needed). Clicking Reserve holds the deal for 35 minutes while the investor pays; the 72-hour window starts once Stripe confirms the hold.
- Sourcer dashboard (referred buyers, attributed deals, fee summary, invite activity)
- Re-analysis workflow: operator updates price → job to existing scout-api → updated analysis returned
- Agent publish flow: the Grok bot agents that currently publish deals to Trello push qualified deals into the marketplace through an endpoint authenticated with a shared API key in a request header. The payload matches the Trello card data: title, price, property types, location/outcode, photo URLs, analysis summary and source reference. Photos arrive as URLs and are downloaded into the app's photo storage. Yield is optional for agent-pushed deals and left empty when not provided. The operator can still create deals manually.
- Operator publish/import flow from the sourcing side: a later operator import from scout-api (separate from the agent push)

## 4. Data - What are we storing?

- Users (roles, invite status, partner profile: tags, geography as outcodes or postcode areas, each outcode with an optional radius/UK-wide flag, slug, invite link)
- Deals (title, price, yield, photos, analysis summary, status, property-type tags, location/outcode, source reference)
- Investor requirements (per partner-linked investor: property types, locations as outcodes or postcode areas, each outcode with an optional radius; editable by the owning partner, read-only to the investor)
- Property types the app starts with: Consented Sites, Permitted Development, Short Leases, Residential Blocks
- Reservations (deal, investor, deposit status, 72h expiry, Stripe payment intent)
- Attributions (partner ↔ investor, partner ↔ deal sale)
- Invite activity and recommendations
- Fee records (2% operator direct or 1% partner)
- Analysis versions (history of re-analysis results)

## 5. Tech - What stack are we using?

- Frontend: Nuxt 4 + `@nuxt/ui` v4 (separate folder)
- Backend: FastAPI + SQLAlchemy (separate folder)
- Database: PostgreSQL
- Payments: Stripe (deposits now, full purchase later)
- Auth: invite-only (custom or library TBD)
- Integration: existing scout-api (re-analysis jobs and deal data only)
- Integration: Grok bot agents push deals in (shared API key in a header)
- Deployment: Docker Compose locally; production host TBD

## 6. Monetize - How will this make money?

Success fees on closed deals:
- Operator sells direct to an investor → 2% of the deal price
- Partner attributes the buyer (via their landing page, invite, or recommend/send) → 1% of the deal price to the partner

No subscription or listing fees in the MVP.

## 7. UI/UX - How should this look and feel?

Clean, professional, investor-focused. Light theme by default, with a colour-mode toggle for dark mode; plenty of white space, clear deal cards with price/yield/status badges. Partner landing pages feel personal but still on-brand. Dashboard for partners emphasises invite tools (link + QR + share) and recommended deals. Deal detail page is scannable with key metrics and a prominent “Reserve for 72 hours” CTA. Mobile-friendly for networking events (QR sharing).

## 8. Deployment - Where and how will this ship?

Local development via Docker Compose (Postgres + FastAPI + Nuxt).  
Production host not yet chosen (likely a platform that supports Docker or separate frontend/backend deploys).  
Build/start commands and env vars to be defined once the host is selected.  
Health check: `/health` on the backend.  
Database: managed Postgres.  
No workers or cron required for MVP (reservation expiry can be checked on access or a simple scheduled task later).

## 9. Usage model and constraints (optional)

- Expected scale: low dozens of partners, low hundreds of investors, tens of active deals at a time.
- Internet-facing but invite-only.
- Users are trusted (invited partners and their investors); not adversarial.
- Single operator; multi-partner but not multi-tenant SaaS in the traditional sense.
- No specific compliance or audit requirements beyond normal commercial data handling.
- Explicit non-requirements for MVP: public self-serve signup, full purchase flow, sourcer-uploaded deals, advanced email automation.