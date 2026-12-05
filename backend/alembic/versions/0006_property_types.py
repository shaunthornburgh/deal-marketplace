"""property types: replace the seven starting types with four

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TYPES = "ARRAY['consented-sites','permitted-development','short-leases','residential-blocks']::varchar[]"


def upgrade() -> None:
    # Old types are cleared, not mapped (feature 18). Deals must keep at least one tag
    # (ck_deals_tags_not_empty), so each deal gets one new type at random; random() is
    # volatile, so it is evaluated per row. The operator can correct it on the edit form.
    op.execute(
        f"UPDATE deals SET property_type_tags = ARRAY[({NEW_TYPES})[1 + floor(random() * 4)::int]]::varchar[]"
    )
    # Partner criteria keep only new types; an empty list means all property types.
    op.execute(
        f"UPDATE partner_profiles SET property_type_tags = "
        f"ARRAY(SELECT t FROM unnest(property_type_tags) AS t WHERE t = ANY({NEW_TYPES}))::varchar[]"
    )


def downgrade() -> None:
    # The old tags were cleared on purpose and cannot be restored, so there is nothing to undo.
    pass
