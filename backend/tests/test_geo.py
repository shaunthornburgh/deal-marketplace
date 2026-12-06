import pytest

from app.geo import distance_km, position


def test_known_outcodes_have_positions() -> None:
    assert position("M1") is not None
    assert position("SW1A") is not None
    assert position("ZZ9") is None


def test_distances_are_plausible() -> None:
    assert distance_km("M1", "M20") == pytest.approx(6, abs=3)
    assert distance_km("M1", "SW1A") == pytest.approx(262, abs=10)
    assert distance_km("M1", "M1") == 0
    assert distance_km("M1", "ZZ9") is None
