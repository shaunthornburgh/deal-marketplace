"""invite tools

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-07 12:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0009'
down_revision: Union[str, None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHANNELS = ('link', 'qr', 'share', 'direct')


def upgrade() -> None:
    invite_channel = postgresql.ENUM(*CHANNELS, name='invite_channel')
    invite_channel.create(op.get_bind())
    channel = postgresql.ENUM(*CHANNELS, name='invite_channel', create_type=False)
    op.create_table(
        'landing_visits',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('partner_id', sa.Uuid(), nullable=False),
        sa.Column('channel', channel, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['partner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_landing_visits_partner_created', 'landing_visits', ['partner_id', 'created_at'])
    op.add_column('access_requests', sa.Column('channel', channel, nullable=True))


def downgrade() -> None:
    op.drop_column('access_requests', 'channel')
    op.drop_index('ix_landing_visits_partner_created', table_name='landing_visits')
    op.drop_table('landing_visits')
    postgresql.ENUM(name='invite_channel').drop(op.get_bind())
