import pytest

from app.deals import MAX_PHOTO_REQUEST_BYTES, photo_upload_rejection

PHOTOS = "/deals/f749916f-8461-45b3-a4b1-037c398ffdea/photos"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", PHOTOS),
        ("POST", "/deals"),
        ("POST", f"{PHOTOS}/4934321d-9ff7-4d11-9358-a05b7173507e"),
        ("DELETE", f"{PHOTOS}/4934321d-9ff7-4d11-9358-a05b7173507e"),
        ("POST", "/invites"),
    ],
)
def test_other_requests_pass_through_even_when_huge(method: str, path: str) -> None:
    assert photo_upload_rejection(method, path, {"content-length": str(10**12)}) is None
    assert photo_upload_rejection(method, path, {}) is None


@pytest.mark.parametrize("headers", [{}, {"content-length": "abc"}, {"content-length": "-5"}, {"content-length": ""}])
def test_upload_without_valid_length_is_411(headers: dict[str, str]) -> None:
    assert photo_upload_rejection("POST", PHOTOS, headers) == 411


def test_upload_size_boundary() -> None:
    at_limit = {"content-length": str(MAX_PHOTO_REQUEST_BYTES)}
    over_limit = {"content-length": str(MAX_PHOTO_REQUEST_BYTES + 1)}
    assert photo_upload_rejection("POST", PHOTOS, at_limit) is None
    assert photo_upload_rejection("POST", f"{PHOTOS}/", at_limit) is None
    assert photo_upload_rejection("POST", PHOTOS, over_limit) == 413
    assert photo_upload_rejection("POST", PHOTOS, {"content-length": "1024"}) is None
