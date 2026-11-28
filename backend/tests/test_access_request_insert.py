import uuid

from sqlalchemy.dialects import postgresql

from app.routers.landing import access_request_insert
from app.schemas import AccessRequestIn


def test_conflict_target_uses_literal_pending_predicate() -> None:
    payload = AccessRequestIn(name="Rita", email="rita@example.com", phone="07700 900123")
    compiled = access_request_insert(uuid.uuid4(), payload).compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "ON CONFLICT (partner_id, email) WHERE status = 'pending' DO NOTHING" in sql
    assert "pending" not in compiled.params.values()
    assert not any(name.startswith("status") for name in compiled.params)
