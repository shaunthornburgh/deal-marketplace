"""Landing visit tracking, access-request channels, and the partner invite API (feature 9)."""

import segno
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import pytest

from app.config import settings
from app.models import PartnerProfile, Role
from app.security import REF_COOKIE
from tests.factories import make_user

PHONE = "07700 900123"


@pytest.fixture
async def partners(db: AsyncSession, login):
    pat = await make_user(db, Role.partner, "Pat Partner")
    rival = await make_user(db, Role.partner, "Rival Partner")
    return {
        "pat": pat,
        "pat_slug": (await db.get(PartnerProfile, pat.id)).slug,
        "rival_slug": (await db.get(PartnerProfile, rival.id)).slug,
        "pat_client": await login(pat),
        "rival_client": await login(rival),
        "investor": await login(await make_user(db, Role.investor)),
        "op": await login(await make_user(db, Role.operator)),
    }


async def _visits(db: AsyncSession) -> list[tuple[str, str]]:
    rows = await db.execute(
        text("SELECT p.slug, v.channel FROM landing_visits v JOIN partner_profiles p ON p.user_id = v.partner_id ORDER BY v.created_at")
    )
    return [tuple(r) for r in rows.all()]


async def test_first_anonymous_visit_is_recorded_with_its_channel(db, client, partners) -> None:
    slug = partners["pat_slug"]
    response = await client.get(f"/landing/{slug}?via=qr")
    assert response.status_code == 200
    assert response.json() == {"slug": slug, "display_name": "Pat Partner", "bio": ""}
    assert REF_COOKIE in response.cookies
    assert await _visits(db) == [(slug, "qr")]

    # The same browser again (now carrying the cookie), any channel: not a new visit.
    await client.get(f"/landing/{slug}?via=link")
    await client.get(f"/landing/{partners['rival_slug']}?via=share")
    assert await _visits(db) == [(slug, "qr")]


@pytest.mark.parametrize("query", ["", "?via=", "?via=email", "?via=QR"])
async def test_untagged_or_unknown_via_counts_as_direct(db, client, partners, query) -> None:
    assert (await client.get(f"/landing/{partners['pat_slug']}{query}")).status_code == 200
    assert await _visits(db) == [(partners["pat_slug"], "direct")]


async def test_overlong_via_still_loads_as_direct(db, client, partners) -> None:
    response = await client.get(f"/landing/{partners['pat_slug']}?via={'x' * 500}")
    assert response.status_code == 200
    assert await _visits(db) == [(partners["pat_slug"], "direct")]


async def test_signed_in_and_unknown_slug_record_nothing(db, client, partners) -> None:
    assert (await partners["investor"].get(f"/landing/{partners['pat_slug']}?via=qr")).status_code == 200
    assert (await client.get("/landing/no-such-partner?via=qr")).status_code == 404
    assert await _visits(db) == []


async def _request(client, slug: str, email: str, **extra):
    body = {"name": "Visitor", "email": email, "phone": PHONE, **extra}
    return await client.post(f"/landing/{slug}/access-requests", json=body)


async def test_access_request_stores_channel(db, client, partners) -> None:
    slug = partners["pat_slug"]
    assert (await _request(client, slug, "a@test.example", channel="share")).status_code == 202
    assert (await _request(client, slug, "b@test.example")).status_code == 202
    bad = await _request(client, slug, "c@test.example", channel="email")
    assert bad.status_code == 422
    rows = (await db.execute(text("SELECT email, channel FROM access_requests ORDER BY email"))).all()
    assert [tuple(r) for r in rows] == [("a@test.example", "share"), ("b@test.example", "direct")]


async def test_invite_link_and_qr(partners) -> None:
    pat, slug = partners["pat_client"], partners["pat_slug"]
    link = await pat.get("/me/invite-link")
    assert link.json() == {"url": f"{settings.frontend_base_url}/s/{slug}"}

    svg = await pat.get("/me/invite-qr.svg")
    assert svg.headers["content-type"] == "image/svg+xml"
    assert svg.headers["cache-control"] == "private, max-age=300"
    png = await pat.get("/me/invite-qr.png")
    assert png.headers["content-type"] == "image/png"
    assert png.headers["content-disposition"] == f'attachment; filename="invite-qr-{slug}.png"'

    from app.invite_tools import qr_png, qr_svg

    expected = f"{settings.frontend_base_url}/s/{slug}?via=qr"
    assert svg.content == qr_svg(expected) and png.content == qr_png(expected)
    assert segno.make(expected, error="m").designator  # The URL fits a QR symbol.


@pytest.mark.parametrize("path", ["/me/invite-link", "/me/invite-qr.svg", "/me/invite-qr.png", "/me/invite-activity"])
async def test_partner_only(client, partners, path) -> None:
    assert (await client.get(path)).status_code == 401
    assert (await partners["investor"].get(path)).status_code == 403
    assert (await partners["op"].get(path)).status_code == 403


async def test_partner_without_profile_gets_404(db, partners) -> None:
    await db.execute(text("DELETE FROM partner_profiles WHERE user_id = :id"), {"id": partners["pat"].id})
    await db.commit()
    response = await partners["pat_client"].get("/me/invite-activity")
    assert (response.status_code, response.json()["detail"]) == (404, "no_profile")


EMPTY = {"last_30_days": 0, "all_time": 0}


def _window(recent: int, total: int) -> dict[str, int]:
    return {"last_30_days": recent, "all_time": total}


async def test_activity_funnel(db, client, partners) -> None:
    pat_id = partners["pat"].id
    activity = (await partners["pat_client"].get("/me/invite-activity")).json()
    assert [c["channel"] for c in activity["channels"]] == ["link", "qr", "share", "direct"]
    assert all(c[k] == EMPTY for c in activity["channels"] for k in ("visits", "requests", "joined"))

    inviter = (await db.execute(text("SELECT id FROM users WHERE role = 'operator' LIMIT 1"))).scalar()
    await db.execute(
        text(
            "INSERT INTO landing_visits (id, partner_id, channel, created_at) VALUES "
            "(gen_random_uuid(), :p, 'qr', now()), (gen_random_uuid(), :p, 'qr', now() - interval '31 days'), "
            "(gen_random_uuid(), :p, 'link', now() - interval '29 days')"
        ),
        {"p": pat_id},
    )
    # Requests: one recent qr that was accepted, one old share (accepted long ago), one legacy null.
    await db.execute(
        text(
            "INSERT INTO access_requests (id, partner_id, name, email, phone, channel, created_at, status) VALUES "
            "('00000000-0000-0000-0000-000000000001', :p, 'A', 'a@x.example', '07700900123', 'qr', now(), 'approved'), "
            "('00000000-0000-0000-0000-000000000002', :p, 'B', 'b@x.example', '07700900123', 'share', now() - interval '40 days', 'approved'), "
            "('00000000-0000-0000-0000-000000000003', :p, 'C', 'c@x.example', '07700900123', NULL, now(), 'pending')"
        ),
        {"p": pat_id},
    )
    await db.execute(
        text(
            "INSERT INTO invites (id, email, role, token_hash, invited_by_id, created_at, expires_at, accepted_at, access_request_id) VALUES "
            "(gen_random_uuid(), 'a@x.example', 'investor', repeat('a', 64), :op, now(), now() + interval '7 days', now(), '00000000-0000-0000-0000-000000000001'), "
            "(gen_random_uuid(), 'b@x.example', 'investor', repeat('b', 64), :op, now() - interval '40 days', now(), now() - interval '39 days', '00000000-0000-0000-0000-000000000002'), "
            "(gen_random_uuid(), 'z@x.example', 'investor', repeat('c', 64), :op, now(), now() + interval '7 days', now(), NULL)"
        ),
        {"op": inviter},
    )
    await db.commit()
    # The rival's activity is separate.
    await client.get(f"/landing/{partners['rival_slug']}?via=link")

    channels = {c["channel"]: c for c in (await partners["pat_client"].get("/me/invite-activity")).json()["channels"]}
    assert channels["link"] == {"channel": "link", "visits": _window(1, 1), "requests": EMPTY, "joined": EMPTY}
    assert channels["qr"] == {"channel": "qr", "visits": _window(1, 2), "requests": _window(1, 1), "joined": _window(1, 1)}
    assert channels["share"] == {"channel": "share", "visits": EMPTY, "requests": _window(0, 1), "joined": _window(0, 1)}
    assert channels["direct"] == {"channel": "direct", "visits": EMPTY, "requests": _window(1, 1), "joined": EMPTY}

    rival = (await partners["rival_client"].get("/me/invite-activity")).json()["channels"]
    assert rival[0]["visits"] == _window(1, 1)
    assert all(c["requests"] == EMPTY for c in rival)
