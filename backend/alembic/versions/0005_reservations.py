"""reservations

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-28 03:21:30.400428
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('reservations',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('deal_id', sa.Uuid(), nullable=False),
    sa.Column('investor_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Enum('active', 'expired', 'cancelled', 'released', 'completed', name='reservation_status'), server_default='active', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['deal_id'], ['deals.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['investor_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_reservations_deal_id'), 'reservations', ['deal_id'], unique=False)
    op.create_index(op.f('ix_reservations_investor_id'), 'reservations', ['investor_id'], unique=False)
    op.create_index('uq_reservations_active_deal', 'reservations', ['deal_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_index('uq_reservations_active_investor', 'reservations', ['investor_id'], unique=True, postgresql_where=sa.text("status = 'active'"))


def downgrade() -> None:
    op.drop_index('uq_reservations_active_investor', table_name='reservations', postgresql_where=sa.text("status = 'active'"))
    op.drop_index('uq_reservations_active_deal', table_name='reservations', postgresql_where=sa.text("status = 'active'"))
    op.drop_index(op.f('ix_reservations_investor_id'), table_name='reservations')
    op.drop_index(op.f('ix_reservations_deal_id'), table_name='reservations')
    op.drop_table('reservations')
    sa.Enum(name='reservation_status').drop(op.get_bind())
