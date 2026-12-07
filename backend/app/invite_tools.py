"""Partner invite tools (feature 9): the personal link, its QR code, and the invite funnel."""

import io
import math
import uuid
from datetime import datetime, timedelta

import segno
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AccessRequest, Invite, InviteChannel, LandingVisit

ACTIVITY_WINDOW = timedelta(days=30)
CHANNEL_ORDER = (InviteChannel.link, InviteChannel.qr, InviteChannel.share, InviteChannel.direct)
QR_ERROR = "m"
QR_BORDER = 4
QR_MIN_PNG_PX = 600
QR_SVG_SCALE = 8


def landing_url(slug: str) -> str:
    return f"{settings.frontend_base_url}/s/{slug}"


def invite_url(slug: str, channel: InviteChannel) -> str:
    """The partner's landing page, tagged with the channel unless it is `direct`."""
    url = landing_url(slug)
    return url if channel == InviteChannel.direct else f"{url}?via={channel.value}"


def _qr(url: str) -> segno.QRCode:
    return segno.make(url, error=QR_ERROR)


def png_scale(qr: segno.QRCode) -> int:
    width, _ = qr.symbol_size(scale=1, border=QR_BORDER)
    return math.ceil(QR_MIN_PNG_PX / width)


def qr_svg(url: str) -> bytes:
    out = io.BytesIO()
    _qr(url).save(out, kind="svg", scale=QR_SVG_SCALE, border=QR_BORDER)
    return out.getvalue()


def qr_png(url: str) -> bytes:
    qr = _qr(url)
    out = io.BytesIO()
    qr.save(out, kind="png", scale=png_scale(qr), border=QR_BORDER)
    return out.getvalue()


def _counts(rows) -> dict[InviteChannel, tuple[int, int]]:
    return {InviteChannel(channel or InviteChannel.direct): (recent, total) for channel, recent, total in rows}


async def invite_activity(db: AsyncSession, partner_id: uuid.UUID, now: datetime) -> list[dict]:
    """Visits, access requests and joined investors per channel, last 30 days and all time."""
    since = now - ACTIVITY_WINDOW

    def tally(when):
        return func.count().filter(when >= since), func.count()

    visits = await db.execute(
        select(LandingVisit.channel, *tally(LandingVisit.created_at))
        .where(LandingVisit.partner_id == partner_id)
        .group_by(LandingVisit.channel)
    )
    # Pre-feature requests have no channel and count as direct.
    request_channel = func.coalesce(AccessRequest.channel, InviteChannel.direct)
    requests = await db.execute(
        select(request_channel, *tally(AccessRequest.created_at))
        .where(AccessRequest.partner_id == partner_id)
        .group_by(request_channel)
    )
    joined = await db.execute(
        select(request_channel, *tally(Invite.accepted_at))
        .join(AccessRequest, and_(AccessRequest.id == Invite.access_request_id))
        .where(AccessRequest.partner_id == partner_id, Invite.accepted_at.is_not(None))
        .group_by(request_channel)
    )
    by_kind = {"visits": _counts(visits.all()), "requests": _counts(requests.all()), "joined": _counts(joined.all())}
    return [
        {
            "channel": channel,
            **{
                kind: dict(zip(("last_30_days", "all_time"), counts.get(channel, (0, 0)), strict=True))
                for kind, counts in by_kind.items()
            },
        }
        for channel in CHANNEL_ORDER
    ]


