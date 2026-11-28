from datetime import datetime, timedelta, timezone

import pytest

from app.models import DealStatus
from app.reservations import cooldown_ends_at, reservation_expires_at, reserve_rejection

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def test_window_and_cooldown_offsets() -> None:
    assert reservation_expires_at(NOW) == NOW + timedelta(hours=72)
    assert cooldown_ends_at(NOW) == NOW + timedelta(hours=24)


def test_available_deal_with_no_blockers_is_allowed() -> None:
    assert reserve_rejection(DealStatus.available, False, None, NOW) is None


@pytest.mark.parametrize("status", [DealStatus.reserved, DealStatus.sold])
def test_unavailable_deal(status: DealStatus) -> None:
    assert reserve_rejection(status, False, None, NOW) == "deal_not_available"


def test_investor_with_active_reservation() -> None:
    assert reserve_rejection(DealStatus.available, True, None, NOW) == "already_reserving"


def test_cooldown_boundary() -> None:
    assert reserve_rejection(DealStatus.available, False, NOW + timedelta(seconds=1), NOW) == "cooldown"
    assert reserve_rejection(DealStatus.available, False, NOW, NOW) is None
    assert reserve_rejection(DealStatus.available, False, NOW - timedelta(hours=1), NOW) is None


def test_precedence() -> None:
    later = NOW + timedelta(hours=1)
    assert reserve_rejection(DealStatus.reserved, True, later, NOW) == "deal_not_available"
    assert reserve_rejection(DealStatus.available, True, later, NOW) == "already_reserving"
