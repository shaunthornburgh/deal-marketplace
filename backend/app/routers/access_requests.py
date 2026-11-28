import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import AccessRequest, AccessRequestStatus, Role, User
from app.routers.invites import invite_out, issue_invite
from app.schemas import AccessRequestOut, InviteOut
from app.security import now

router = APIRouter(prefix="/access-requests", tags=["access-requests"])

partner_only = require_roles(Role.partner)


async def _pending_for_update(db: AsyncSession, request_id: uuid.UUID, partner: User) -> AccessRequest:
    request = await db.scalar(
        select(AccessRequest)
        .where(AccessRequest.id == request_id, AccessRequest.partner_id == partner.id)
        .with_for_update()
    )
    if request is None:
        raise HTTPException(status_code=404, detail="request_not_found")
    if request.status != AccessRequestStatus.pending:
        raise HTTPException(status_code=409, detail="request_not_pending")
    return request


@router.get("", response_model=list[AccessRequestOut])
async def list_requests(
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> list[AccessRequest]:
    pending_first = case((AccessRequest.status == AccessRequestStatus.pending, 0), else_=1)
    query = (
        select(AccessRequest)
        .where(AccessRequest.partner_id == partner.id)
        .order_by(pending_first, AccessRequest.created_at.desc())
    )
    return list(await db.scalars(query))


@router.post("/{request_id}/approve", status_code=201, response_model=InviteOut)
async def approve_request(
    request_id: uuid.UUID,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> InviteOut:
    request = await _pending_for_update(db, request_id, partner)
    invite = await issue_invite(db, partner, request.email, Role.investor, request.id)
    request.status = AccessRequestStatus.approved
    request.decided_at = now()
    await db.commit()
    await db.refresh(invite, ["invited_by"])
    return invite_out(invite)


@router.post("/{request_id}/dismiss", response_model=AccessRequestOut)
async def dismiss_request(
    request_id: uuid.UUID,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> AccessRequest:
    request = await _pending_for_update(db, request_id, partner)
    request.status = AccessRequestStatus.dismissed
    request.decided_at = now()
    await db.commit()
    return request
