from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import (
    access_requests,
    agent,
    auth,
    deals,
    invites,
    landing,
    partners,
    reservations,
    stripe_webhook,
)
from app.upload_limit import PhotoUploadLimitMiddleware

app = FastAPI(title="Deal Marketplace API")

# Added before CORS so CORS stays outermost and its headers reach early 413/411 responses.
app.add_middleware(PhotoUploadLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_base_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(invites.router)
app.include_router(deals.router)
app.include_router(reservations.router)
app.include_router(landing.router)
app.include_router(access_requests.router)
app.include_router(partners.router)
app.include_router(stripe_webhook.router)
app.include_router(agent.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
