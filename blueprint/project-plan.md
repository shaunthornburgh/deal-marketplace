# Project Plan: Deal Marketplace

## Vision
A private marketplace where the operator sources UK commercial / mixed-use property deals. Partners (sourcers) can sell those deals to their own investors (1% fee) or the operator can sell direct (2% fee). Partners get personalised landing pages, attribution, and tools to invite and recommend deals. Buyers can browse, reserve with a deposit (72-hour exclusive window), or buy outright.

## Core users
- **Operator** — sources deals, publishes them, can sell direct, manages re-analysis
- **Partner / Sourcer** — has a landing page, invites investors, recommends deals, earns 1% on attributed sales
- **Investor** — invited only, browses matching deals, reserves or buys

## Key rules
- Invite-only signup
- Partner visibility filtered by property-type tags + geography (outcodes / radius / UK-wide)
- Fee split:
  - Operator sells direct → 2%
  - Partner attributes the buyer → 1% to partner
- Deal status: Available → Reserved (72h) → Sold / Released
- Re-analysis: operator updates price → job sent to scout-api → updated analysis returned

## Main features
- Deal catalogue with filters and partner-specific matching
- Partner landing pages (`/s/{slug}`) with attribution
- Invite tools (link, QR, share) + recommend/send deal (to existing investors or new people via email)
- Operator can share any deal directly
- 72-hour reservation with Stripe deposit
- Sourcer dashboard (referred buyers, attributed deals, fees, invites)
- Re-analysis workflow back to scout-api
- Operator publish / import from sourcing side

## Technical notes
- Separate frontend (Nuxt) and backend (FastAPI) folders
- PostgreSQL
- Stripe for deposits (and later full purchases)
- Integration with existing scout-api only for re-analysis jobs and deal data
