"""Partner recommend / send deal (feature 10)."""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DealRecommendation, PartnerProfile, Role, User
from app.schemas import DealRecommendationOut


async def recommendations_for(
    db: AsyncSession, viewer: User, deal_ids: list[uuid.UUID] | None = None
) -> dict[uuid.UUID, DealRecommendationOut]:
    """The viewer's recommendations by deal id, in one query. Only investors receive recommendations."""
    if viewer.role != Role.investor:
        return {}
    query = (
        select(DealRecommendation, PartnerProfile.display_name)
        .join(PartnerProfile, PartnerProfile.user_id == DealRecommendation.partner_id)
        .where(DealRecommendation.investor_id == viewer.id)
    )
    if deal_ids is not None:
        query = query.where(DealRecommendation.deal_id.in_(deal_ids))
    return {
        row.deal_id: DealRecommendationOut(partner_name=name, note=row.note, created_at=row.created_at)
        for row, name in await db.execute(query)
    }
