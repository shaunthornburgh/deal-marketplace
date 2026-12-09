"""Feature 13: downloading agent photo URLs, with no real network."""
import asyncio

import httpx
import pytest

from app import photo_fetch
from app.deals import MAX_PHOTO_BYTES
from app.photo_fetch import PhotoFetchError, fetch_photo

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 100


@pytest.fixture
def resolve(monkeypatch: pytest.MonkeyPatch):
    answers: dict[str, list[str]] = {}

    async def fake(host: str, port: int) -> list[str]:
        if host not in answers:
            raise OSError("no such host")
        return answers[host]

    monkeypatch.setattr(photo_fetch, "_resolve", fake)
    return answers


def _serve(status: int = 200, body: bytes = JPEG, headers: dict | None = None) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, content=body, headers=headers or {}))


@pytest.mark.parametrize("body, content_type", [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")])
async def test_downloads_supported_images(resolve, body: bytes, content_type: str) -> None:
    resolve["photos.example.com"] = ["93.184.216.34"]
    data, detected = await fetch_photo("https://photos.example.com/a.jpg", transport=_serve(body=body))
    assert (data, detected) == (body, content_type)


@pytest.mark.parametrize(
    "url",
    ["ftp://photos.example.com/a.jpg", "file:///etc/passwd", "not a url", "https://", "https://x.example/" + "a" * 2000],
)
async def test_invalid_urls(resolve, url: str) -> None:
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo(url, transport=_serve())
    assert err.value.reason == "invalid_url"


@pytest.mark.parametrize(
    "addresses",
    [["127.0.0.1"], ["10.0.0.5"], ["172.18.0.3"], ["192.168.1.1"], ["169.254.169.254"], ["::1"], ["0.0.0.0"],
     ["93.184.216.34", "10.0.0.5"]],
)
async def test_blocks_non_public_hosts(resolve, addresses: list[str]) -> None:
    resolve["internal.example.com"] = addresses
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("http://internal.example.com/a.jpg", transport=_serve())
    assert err.value.reason == "blocked_host"


async def test_unresolvable_host_is_unreachable(resolve) -> None:
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("https://missing.example.com/a.jpg", transport=_serve())
    assert err.value.reason == "unreachable"


async def test_connection_error_is_unreachable(resolve) -> None:
    resolve["photos.example.com"] = ["93.184.216.34"]

    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("https://photos.example.com/a.jpg", transport=httpx.MockTransport(fail))
    assert err.value.reason == "unreachable"


@pytest.mark.parametrize("status", [301, 302, 404, 500])
async def test_non_200_including_redirects_is_bad_status(resolve, status: int) -> None:
    resolve["photos.example.com"] = ["93.184.216.34"]
    transport = _serve(status=status, headers={"location": "http://127.0.0.1/"})
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("https://photos.example.com/a.jpg", transport=transport)
    assert err.value.reason == "bad_status"


async def test_too_large(resolve) -> None:
    resolve["photos.example.com"] = ["93.184.216.34"]
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("https://photos.example.com/a.jpg", transport=_serve(body=JPEG + b"0" * MAX_PHOTO_BYTES))
    assert err.value.reason == "too_large"


async def test_unsupported_image(resolve) -> None:
    resolve["photos.example.com"] = ["93.184.216.34"]
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("https://photos.example.com/a.gif", transport=_serve(body=b"GIF89a" + b"0" * 50))
    assert err.value.reason == "unsupported_image"


@pytest.mark.parametrize(
    "url, address, expected_url, host_header",
    [
        ("https://photos.example.com/a.jpg?x=1", "93.184.216.34", "https://93.184.216.34/a.jpg?x=1", "photos.example.com"),
        ("http://photos.example.com:8080/a.jpg", "93.184.216.34", "http://93.184.216.34:8080/a.jpg", "photos.example.com:8080"),
        ("https://photos.example.com/a.jpg", "2606:2800:220:1::1", "https://[2606:2800:220:1::1]/a.jpg", "photos.example.com"),
    ],
)
async def test_connects_to_the_checked_address_not_the_hostname(
    resolve, url: str, address: str, expected_url: str, host_header: str
) -> None:
    """F-28: httpx must not look the name up again, or DNS rebinding could reach internal hosts."""
    resolve["photos.example.com"] = [address]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=JPEG)

    await fetch_photo(url, transport=httpx.MockTransport(handler))
    (request,) = seen
    assert str(request.url) == expected_url
    assert request.headers["host"] == host_header
    expected_sni = {"sni_hostname": "photos.example.com"} if url.startswith("https") else {}
    assert {k: v for k, v in request.extensions.items() if k == "sni_hostname"} == expected_sni


async def test_slow_lookup_is_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(host: str, port: int) -> list[str]:
        await asyncio.sleep(1)
        return ["93.184.216.34"]

    monkeypatch.setattr(photo_fetch, "_resolve", slow)
    monkeypatch.setattr(photo_fetch, "TIMEOUT_SECONDS", 0.05)
    with pytest.raises(PhotoFetchError) as err:
        await fetch_photo("https://photos.example.com/a.jpg", transport=_serve())
    assert err.value.reason == "unreachable"
