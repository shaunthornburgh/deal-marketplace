from datetime import timedelta

from app.models import Invite
from app.routers.invites import _status
from app.security import hash_token, now


def make_invite(**overrides: object) -> Invite:
    fields: dict[str, object] = {"expires_at": now() + timedelta(days=1), "accepted_at": None}
    fields.update(overrides)
    return Invite(**fields)


def test_unexpired_unaccepted_invite_is_pending() -> None:
    assert _status(make_invite()) == "pending"


def test_invite_past_expiry_is_expired() -> None:
    assert _status(make_invite(expires_at=now() - timedelta(seconds=1))) == "expired"


def test_accepted_wins_over_expiry() -> None:
    invite = make_invite(expires_at=now() - timedelta(days=1), accepted_at=now() - timedelta(days=2))
    assert _status(invite) == "accepted"


def test_hash_token_is_stable_sha256_hex() -> None:
    digest = hash_token("abc")
    assert digest == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert hash_token("abc") == digest
    assert hash_token("abd") != digest
