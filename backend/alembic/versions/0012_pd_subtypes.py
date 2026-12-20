"""PD subtypes on deals, partner criteria and investor requirements

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-20 10:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0012'
down_revision: Union[str, None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing PD deals keep no subtype; the operator picks one when next editing them.
    op.add_column('deals', sa.Column('pd_subtype', sa.String(32), nullable=True))
    op.create_check_constraint(
        'ck_deals_pd_subtype',
        'deals',
        "pd_subtype IS NULL OR (pd_subtype IN ('shops-with-uppers', 'office-blocks', 'other-class-e') "
        "AND 'permitted-development' = ANY(property_type_tags))",
    )
    for table in ('partner_profiles', 'investor_requirements'):
        op.add_column(
            table,
            sa.Column('pd_subtypes', postgresql.ARRAY(sa.String(32)), server_default='{}', nullable=False),
        )


def downgrade() -> None:
    for table in ('investor_requirements', 'partner_profiles'):
        op.drop_column(table, 'pd_subtypes')
    op.drop_constraint('ck_deals_pd_subtype', 'deals', type_='check')
    op.drop_column('deals', 'pd_subtype')
