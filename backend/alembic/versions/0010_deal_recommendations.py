"""deal recommendations

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-07 16:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0010'
down_revision: Union[str, None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    postgresql.ENUM('recommend', 'send', name='recommendation_kind').create(op.get_bind())
    kind = postgresql.ENUM('recommend', 'send', name='recommendation_kind', create_type=False)
    op.add_column('invites', sa.Column('deal_id', sa.Uuid(), nullable=True))
    op.create_foreign_key('invites_deal_id_fkey', 'invites', 'deals', ['deal_id'], ['id'], ondelete='SET NULL')
    op.create_table(
        'deal_recommendations',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('partner_id', sa.Uuid(), nullable=False),
        sa.Column('deal_id', sa.Uuid(), nullable=False),
        sa.Column('kind', kind, nullable=False),
        sa.Column('investor_id', sa.Uuid(), nullable=True),
        sa.Column('recipient_email', sa.String(length=320), nullable=True),
        sa.Column('invite_id', sa.Uuid(), nullable=True),
        sa.Column('note', sa.Text(), server_default='', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['partner_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deal_id'], ['deals.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['investor_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['invite_id'], ['invites.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_deal_recommendations_partner_id', 'deal_recommendations', ['partner_id'])
    op.create_index(
        'uq_deal_recommendations_deal_investor',
        'deal_recommendations',
        ['deal_id', 'investor_id'],
        unique=True,
        postgresql_where=sa.text('investor_id IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index('uq_deal_recommendations_deal_investor', table_name='deal_recommendations')
    op.drop_index('ix_deal_recommendations_partner_id', table_name='deal_recommendations')
    op.drop_table('deal_recommendations')
    op.drop_constraint('invites_deal_id_fkey', 'invites', type_='foreignkey')
    op.drop_column('invites', 'deal_id')
    postgresql.ENUM(name='recommendation_kind').drop(op.get_bind())
