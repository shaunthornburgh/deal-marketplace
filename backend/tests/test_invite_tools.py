"""Invite link formatting, channel parsing and QR output (feature 9)."""

import io

import pytest
import segno

from app.config import settings
from app.invite_tools import QR_BORDER, QR_MIN_PNG_PX, QR_SVG_SCALE, invite_url, png_scale, qr_png, qr_svg
from app.models import InviteChannel
from app.routers.landing import channel_from_via


def test_invite_url_tags_every_channel_but_direct() -> None:
    base = f"{settings.frontend_base_url}/s/pat-partner"
    assert invite_url("pat-partner", InviteChannel.link) == f"{base}?via=link"
    assert invite_url("pat-partner", InviteChannel.qr) == f"{base}?via=qr"
    assert invite_url("pat-partner", InviteChannel.share) == f"{base}?via=share"
    assert invite_url("pat-partner", InviteChannel.direct) == base


@pytest.mark.parametrize(
    ("via", "channel"),
    [("link", "link"), ("qr", "qr"), ("share", "share"), (None, "direct"), ("", "direct"), ("QR", "direct"), ("direct", "direct"), ("x" * 20, "direct")],
)
def test_channel_from_via_never_raises(via, channel) -> None:
    assert channel_from_via(via) == InviteChannel(channel)


def test_qr_encodes_the_expected_url() -> None:
    url = invite_url("pat-partner", InviteChannel.qr)
    expected = segno.make(url, error="m")

    svg, png = io.BytesIO(), io.BytesIO()
    expected.save(svg, kind="svg", scale=QR_SVG_SCALE, border=QR_BORDER)
    expected.save(png, kind="png", scale=png_scale(expected), border=QR_BORDER)
    assert qr_svg(url) == svg.getvalue()
    assert qr_png(url) == png.getvalue()

    assert qr_svg(url).startswith(b"<?xml") and b"<path" in qr_svg(url)
    assert qr_png(url).startswith(b"\x89PNG\r\n\x1a\n")
    width, _ = expected.symbol_size(scale=png_scale(expected), border=QR_BORDER)
    assert width >= QR_MIN_PNG_PX
