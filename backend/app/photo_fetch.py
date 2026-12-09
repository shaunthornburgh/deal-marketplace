"""Download agent-supplied photo URLs (feature 13).

The URLs come from trusted agents, but a leaked key must not turn the backend into a proxy into
the Docker network or the host, so only public hosts are fetched and redirects are never followed.
"""
import asyncio
import ipaddress
import socket

import httpx

from app.deals import MAX_PHOTO_BYTES, detect_image_type

MAX_URL_LENGTH = 2000
TIMEOUT_SECONDS = 10.0


class PhotoFetchError(Exception):
    """A photo URL couldn't be turned into a stored image. `reason` is part of the API contract."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def _resolve(host: str, port: int) -> list[str]:
    """Every address the host resolves to. A seam for tests."""
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _is_public(address: str) -> bool:
    try:
        return ipaddress.ip_address(address.split("%", 1)[0]).is_global
    except ValueError:
        return False


async def fetch_photo(url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> tuple[bytes, str]:
    """Return the image bytes and their detected content type, or raise PhotoFetchError."""
    if len(url) > MAX_URL_LENGTH:
        raise PhotoFetchError("invalid_url")
    try:
        parsed = httpx.URL(url)
    except (httpx.InvalidURL, TypeError):
        raise PhotoFetchError("invalid_url") from None
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise PhotoFetchError("invalid_url")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            try:
                addresses = await _resolve(parsed.host, port)
            except OSError:
                raise PhotoFetchError("unreachable") from None
            if not addresses or not all(_is_public(address) for address in addresses):
                raise PhotoFetchError("blocked_host")

            # Connect to the address just checked, not the hostname: a second lookup by httpx
            # could answer differently (DNS rebinding, F-28). Host and TLS SNI keep the
            # original name, so virtual hosting and certificate checks still work.
            target = parsed.copy_with(host=addresses[0].split("%", 1)[0])
            extensions = {"sni_hostname": parsed.host} if parsed.scheme == "https" else {}
            async with httpx.AsyncClient(
                transport=transport, follow_redirects=False, timeout=TIMEOUT_SECONDS
            ) as client:
                async with client.stream(
                    "GET", target, headers={"Host": parsed.netloc.decode("ascii")}, extensions=extensions
                ) as response:
                    if response.status_code != 200:
                        raise PhotoFetchError("bad_status")
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_PHOTO_BYTES:
                            raise PhotoFetchError("too_large")
                        chunks.append(chunk)
    except (httpx.HTTPError, TimeoutError):
        raise PhotoFetchError("unreachable") from None

    data = b"".join(chunks)
    content_type = detect_image_type(data[:16])
    if content_type is None:
        raise PhotoFetchError("unsupported_image")
    return data, content_type
