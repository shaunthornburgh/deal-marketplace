"""stripe deposit

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06 01:40:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0008'
down_revision: Union[str, None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

HOLDING = sa.text("status IN ('pending', 'active')")
ACTIVE = sa.text("status = 'active'")
OLD_STATUSES = ('active', 'expired', 'cancelled', 'released', 'completed')


def _recreate_indexes(where: sa.TextClause) -> None:
    op.drop_index('uq_reservations_active_investor', table_name='reservations')
    op.drop_index('uq_reservations_active_deal', table_name='reservations')
    op.create_index('uq_reservations_active_deal', 'reservations', ['deal_id'], unique=True, postgresql_where=where)
    op.create_index('uq_reservations_active_investor', 'reservations', ['investor_id'], unique=True, postgresql_where=where)


def upgrade() -> None:
    # New enum values must be committed before the index predicates below can use them.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE reservation_status ADD VALUE IF NOT EXISTS 'pending'")
        op.execute("ALTER TYPE reservation_status ADD VALUE IF NOT EXISTS 'abandoned'")
    deposit_status = sa.Enum('pending', 'held', 'captured', 'released', name='deposit_status')
    deposit_status.create(op.get_bind())
    op.add_column('reservations', sa.Column('deposit_status', deposit_status, nullable=True))
    op.add_column('reservations', sa.Column('stripe_checkout_session_id', sa.String(length=255), nullable=True))
    op.add_column('reservations', sa.Column('stripe_payment_intent_id', sa.String(length=255), nullable=True))
    op.create_unique_constraint('uq_reservations_stripe_checkout_session_id', 'reservations', ['stripe_checkout_session_id'])
    op.create_unique_constraint('uq_reservations_stripe_payment_intent_id', 'reservations', ['stripe_payment_intent_id'])
    _recreate_indexes(HOLDING)


def downgrade() -> None:
    op.execute("UPDATE reservations SET status = 'expired', ended_at = COALESCE(ended_at, expires_at) WHERE status IN ('pending', 'abandoned')")
    _recreate_indexes(ACTIVE)
    op.drop_constraint('uq_reservations_stripe_payment_intent_id', 'reservations', type_='unique')
    op.drop_constraint('uq_reservations_stripe_checkout_session_id', 'reservations', type_='unique')
    op.drop_column('reservations', 'stripe_payment_intent_id')
    op.drop_column('reservations', 'stripe_checkout_session_id')
    op.drop_column('reservations', 'deposit_status')
    sa.Enum(name='deposit_status').drop(op.get_bind())
    # Postgres cannot drop enum values, so rebuild the type without them.
    op.drop_index('uq_reservations_active_investor', table_name='reservations')
    op.drop_index('uq_reservations_active_deal', table_name='reservations')
    op.execute("ALTER TABLE reservations ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE reservation_status RENAME TO reservation_status_old")
    sa.Enum(*OLD_STATUSES, name='reservation_status').create(op.get_bind())
    op.execute("ALTER TABLE reservations ALTER COLUMN status TYPE reservation_status USING status::text::reservation_status")
    op.execute("ALTER TABLE reservations ALTER COLUMN status SET DEFAULT 'active'")
    op.execute("DROP TYPE reservation_status_old")
    op.create_index('uq_reservations_active_deal', 'reservations', ['deal_id'], unique=True, postgresql_where=ACTIVE)
    op.create_index('uq_reservations_active_investor', 'reservations', ['investor_id'], unique=True, postgresql_where=ACTIVE)
