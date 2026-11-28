import pytest

from app.deals import detect_image_type


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (b"\xff\xd8\xff\xe0\x00\x10JFIF", "image/jpeg"),
        (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "image/png"),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 ", "image/webp"),
    ],
)
def test_detects_supported_images(head: bytes, expected: str) -> None:
    assert detect_image_type(head) == expected


@pytest.mark.parametrize(
    "head",
    [b"", b"hello world", b"GIF89a\x01\x00", b"RIFF\x24\x00\x00\x00WAVEfmt ", b"\x89PNG", b"%PDF-1.7"],
)
def test_rejects_other_bytes(head: bytes) -> None:
    assert detect_image_type(head) is None
