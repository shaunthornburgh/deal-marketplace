"""partner_criteria

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28 03:03:11.872977
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('partner_profiles', sa.Column('property_type_tags', postgresql.ARRAY(sa.String(length=32)), server_default='{}', nullable=False))
    op.add_column('partner_profiles', sa.Column('outcodes', postgresql.ARRAY(sa.String(length=4)), server_default='{}', nullable=False))
    op.add_column('partner_profiles', sa.Column('uk_wide', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('partner_profiles', sa.Column('centre_lat', sa.Float(), nullable=True))
    op.add_column('partner_profiles', sa.Column('centre_lng', sa.Float(), nullable=True))
    op.add_column('partner_profiles', sa.Column('radius_km', sa.Float(), nullable=True))
    op.create_check_constraint(
        'ck_partner_profiles_radius_all_or_none',
        'partner_profiles',
        "(centre_lat IS NULL AND centre_lng IS NULL AND radius_km IS NULL)"
        " OR (centre_lat IS NOT NULL AND centre_lng IS NOT NULL AND radius_km IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint('ck_partner_profiles_radius_all_or_none', 'partner_profiles', type_='check')
    op.drop_column('partner_profiles', 'radius_km')
    op.drop_column('partner_profiles', 'centre_lng')
    op.drop_column('partner_profiles', 'centre_lat')
    op.drop_column('partner_profiles', 'uk_wide')
    op.drop_column('partner_profiles', 'outcodes')
    op.drop_column('partner_profiles', 'property_type_tags')
