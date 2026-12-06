"""investor requirements and per-outcode radius locations (feature 19)

Creates per-investor requirements (property types and locations). Location is now a
list of outcode or postcode-area entries, each outcode with an optional radius, so
partner criteria move from `outcodes` to `locations`, and the raw radius centre and
deal coordinates are removed.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0007'
down_revision: Union[str, None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RADIUS_CHECK = (
    "(centre_lat IS NULL AND centre_lng IS NULL AND radius_km IS NULL)"
    " OR (centre_lat IS NOT NULL AND centre_lng IS NOT NULL AND radius_km IS NOT NULL)"
)
EMPTY_JSON = sa.text("'[]'::jsonb")


def upgrade() -> None:
    op.create_table(
        'investor_requirements',
        sa.Column('investor_id', sa.Uuid(), nullable=False),
        sa.Column('property_type_tags', postgresql.ARRAY(sa.String(length=32)), server_default='{}', nullable=False),
        sa.Column('locations', postgresql.JSONB(), server_default=EMPTY_JSON, nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['investor_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('investor_id'),
    )
    # Existing partner outcodes become location entries without a radius, in their original order.
    op.add_column('partner_profiles', sa.Column('locations', postgresql.JSONB(), server_default=EMPTY_JSON, nullable=False))
    op.execute(
        "UPDATE partner_profiles SET locations = COALESCE("
        "(SELECT jsonb_agg(jsonb_build_object('code', code, 'radius_km', NULL) ORDER BY n)"
        " FROM unnest(outcodes) WITH ORDINALITY AS t(code, n)), '[]'::jsonb)"
    )
    op.drop_column('partner_profiles', 'outcodes')
    op.drop_constraint('ck_partner_profiles_radius_all_or_none', 'partner_profiles', type_='check')
    op.drop_column('partner_profiles', 'radius_km')
    op.drop_column('partner_profiles', 'centre_lng')
    op.drop_column('partner_profiles', 'centre_lat')
    op.drop_constraint('ck_deals_lat_lng_pair', 'deals', type_='check')
    op.drop_column('deals', 'lng')
    op.drop_column('deals', 'lat')


def downgrade() -> None:
    # Radii, the old radius centre and deal coordinates cannot be restored; codes are kept.
    op.add_column('deals', sa.Column('lat', sa.Float(), nullable=True))
    op.add_column('deals', sa.Column('lng', sa.Float(), nullable=True))
    op.create_check_constraint('ck_deals_lat_lng_pair', 'deals', '(lat IS NULL) = (lng IS NULL)')
    op.add_column('partner_profiles', sa.Column('centre_lat', sa.Float(), nullable=True))
    op.add_column('partner_profiles', sa.Column('centre_lng', sa.Float(), nullable=True))
    op.add_column('partner_profiles', sa.Column('radius_km', sa.Float(), nullable=True))
    op.create_check_constraint('ck_partner_profiles_radius_all_or_none', 'partner_profiles', RADIUS_CHECK)
    op.add_column(
        'partner_profiles',
        sa.Column('outcodes', postgresql.ARRAY(sa.String(length=4)), server_default='{}', nullable=False),
    )
    op.execute(
        "UPDATE partner_profiles SET outcodes = ARRAY("
        "SELECT e->>'code' FROM jsonb_array_elements(locations) WITH ORDINALITY AS t(e, n) ORDER BY n"
        ")::varchar[]"
    )
    op.drop_column('partner_profiles', 'locations')
    op.drop_table('investor_requirements')
