# Deal Marketplace

Private marketplace for UK property deals.

## Quick start
```bash
docker compose up --build
```
- Frontend: http://localhost:3000
- Backend: http://localhost:8000
- API docs: http://localhost:8000/docs
- Mailpit (local email inbox): http://localhost:8025

Create the first operator, then sign in at http://localhost:3000/login with the
magic link that arrives in Mailpit:

```bash
docker compose exec backend python -m app.cli create-operator --email you@example.com --name "Your Name"
```

## Structure
- `backend/` — FastAPI
- `frontend/` — Nuxt
- `blueprint/` — AI Blueprint plans
