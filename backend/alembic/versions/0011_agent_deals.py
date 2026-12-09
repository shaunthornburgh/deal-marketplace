"""agent deals: origin, optional yield and creator

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-08 22:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0011'
down_revision: Union[str, None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    postgresql.ENUM('manual', 'agent', name='deal_origin').create(op.get_bind())
    origin = postgresql.ENUM('manual', 'agent', name='deal_origin', create_type=False)
    op.add_column('deals', sa.Column('origin', origin, server_default='manual', nullable=False))
    op.alter_column('deals', 'yield_pct', existing_type=sa.Numeric(5, 2), nullable=True)
    op.alter_column('deals', 'created_by_id', existing_type=sa.Uuid(), nullable=True)
    op.create_check_constraint(
        'ck_deals_creator_unless_agent', 'deals', "origin = 'agent' OR created_by_id IS NOT NULL"
    )
    op.create_index(
        'uq_deals_agent_source_reference',
        'deals',
        ['source_reference'],
        unique=True,
        postgresql_where=sa.text("origin = 'agent'"),
    )


def downgrade() -> None:
    blocking = op.get_bind().scalar(
        sa.text("SELECT count(*) FROM deals WHERE origin = 'agent' OR yield_pct IS NULL")
    )
    if blocking:
        raise RuntimeError(
            f"Cannot downgrade 0011: {blocking} agent-pushed or yield-less deal(s) exist. "
            "Delete them or give them a creator and yield first."
        )
    op.drop_index('uq_deals_agent_source_reference', table_name='deals')
    op.drop_constraint('ck_deals_creator_unless_agent', 'deals', type_='check')
    op.alter_column('deals', 'created_by_id', existing_type=sa.Uuid(), nullable=False)
    op.alter_column('deals', 'yield_pct', existing_type=sa.Numeric(5, 2), nullable=False)
    op.drop_column('deals', 'origin')
    postgresql.ENUM(name='deal_origin').drop(op.get_bind())
