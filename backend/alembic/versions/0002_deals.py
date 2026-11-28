"""deals

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-27 23:55:38.324301
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('deals',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('price_pence', sa.BigInteger(), nullable=False),
    sa.Column('yield_pct', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('analysis_summary', sa.Text(), server_default='', nullable=False),
    sa.Column('status', sa.Enum('available', 'reserved', 'sold', name='deal_status'), server_default='available', nullable=False),
    sa.Column('property_type_tags', postgresql.ARRAY(sa.String(length=32)), nullable=False),
    sa.Column('outcode', sa.String(length=4), nullable=False),
    sa.Column('lat', sa.Float(), nullable=True),
    sa.Column('lng', sa.Float(), nullable=True),
    sa.Column('source_reference', sa.String(length=100), nullable=True),
    sa.Column('created_by_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('(lat IS NULL) = (lng IS NULL)', name='ck_deals_lat_lng_pair'),
    sa.CheckConstraint('cardinality(property_type_tags) > 0', name='ck_deals_tags_not_empty'),
    sa.CheckConstraint('price_pence >= 1', name='ck_deals_price_positive'),
    sa.CheckConstraint('yield_pct >= 0 AND yield_pct <= 100', name='ck_deals_yield_range'),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_deals_outcode'), 'deals', ['outcode'], unique=False)
    op.create_table('deal_photos',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('deal_id', sa.Uuid(), nullable=False),
    sa.Column('filename', sa.String(length=64), nullable=False),
    sa.Column('content_type', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['deal_id'], ['deals.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_deal_photos_deal_id'), 'deal_photos', ['deal_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_deal_photos_deal_id'), table_name='deal_photos')
    op.drop_table('deal_photos')
    op.drop_index(op.f('ix_deals_outcode'), table_name='deals')
    op.drop_table('deals')
    sa.Enum(name='deal_status').drop(op.get_bind())
