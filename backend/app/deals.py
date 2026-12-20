import re
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import ColumnElement

from app.config import settings
from app.models import Deal

if TYPE_CHECKING:
    from app.schemas import DealFilters

PROPERTY_TYPES: tuple[str, ...] = (
    "consented-sites",
    "permitted-development",
    "short-leases",
    "residential-blocks",
)

PERMITTED_DEVELOPMENT = "permitted-development"
# Subtypes of Permitted Development only (feature 14), in canonical order.
PD_SUBTYPES: tuple[str, ...] = (
    "shops-with-uppers",
    "office-blocks",
    "other-class-e",
)


def deal_filter_conditions(filters: "DealFilters") -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.property_type is not None:
        conditions.append(Deal.property_type_tags.any(filters.property_type))
    if filters.pd_subtype is not None:
        conditions.append(Deal.pd_subtype == filters.pd_subtype)
    if filters.min_price_pence is not None:
        conditions.append(Deal.price_pence >= filters.min_price_pence)
    if filters.max_price_pence is not None:
        conditions.append(Deal.price_pence <= filters.max_price_pence)
    if filters.min_yield is not None:
        conditions.append(Deal.yield_pct >= filters.min_yield)
    if filters.status is not None:
        conditions.append(Deal.status == filters.status)
    if filters.outcode is not None:
        conditions.append(Deal.outcode.startswith(filters.outcode, autoescape=True))
    return conditions



MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_PHOTOS_PER_DEAL = 20
# Headroom for multipart boundaries and part headers around the file itself.
MAX_PHOTO_REQUEST_BYTES = MAX_PHOTO_BYTES + 64 * 1024
PHOTO_UPLOAD_PATH = re.compile(r"^/deals/[^/]+/photos/?$")
IMAGE_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def detect_image_type(head: bytes) -> str | None:
    """Identify JPEG, PNG or WebP from the file's leading bytes."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def deal_upload_dir(deal_id: uuid.UUID) -> Path:
    return Path(settings.upload_dir) / str(deal_id)


def photo_path(deal_id: uuid.UUID, filename: str) -> Path:
    return deal_upload_dir(deal_id) / filename


def photo_upload_rejection(method: str, path: str, headers: Mapping[str, str]) -> int | None:
    """Status to reject a photo upload with before its body is read, or None to let it through.

    `headers` uses lowercase names, as ASGI delivers them.
    """
    if method != "POST" or not PHOTO_UPLOAD_PATH.match(path):
        return None
    raw = headers.get("content-length", "").strip()
    if not raw.isdigit():
        return 411
    if int(raw) > MAX_PHOTO_REQUEST_BYTES:
        return 413
    return None
