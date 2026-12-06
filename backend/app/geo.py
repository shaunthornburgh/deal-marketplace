"""Approximate outcode positions from the bundled file, for location radii (feature 19)."""

import csv
import math
from functools import cache
from pathlib import Path

OUTCODES_FILE = Path(__file__).parent / "data" / "outcodes.csv"
EARTH_RADIUS_KM = 6371.0088


@cache
def _positions() -> dict[str, tuple[float, float]]:
    with OUTCODES_FILE.open(encoding="utf-8", newline="") as handle:
        return {row["outcode"]: (float(row["latitude"]), float(row["longitude"])) for row in csv.DictReader(handle)}


def position(outcode: str) -> tuple[float, float] | None:
    return _positions().get(outcode)


def distance_km(a: str, b: str) -> float | None:
    """Great-circle distance between two outcodes' positions, or None if either is unknown."""
    pa, pb = position(a), position(b)
    if pa is None or pb is None:
        return None
    (lat1, lng1), (lat2, lng2) = pa, pb
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    h = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))
