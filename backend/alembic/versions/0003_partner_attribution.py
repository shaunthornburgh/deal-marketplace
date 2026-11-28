"""partner_attribution

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28 02:30:36.646651
"""
from typing import Sequence, Union

from alembic import op
import re
import unicodedata

import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('access_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('partner_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=False),
    sa.Column('status', sa.Enum('pending', 'approved', 'dismissed', name='access_request_status'), server_default='pending', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['partner_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_access_requests_partner_id'), 'access_requests', ['partner_id'], unique=False)
    op.create_index('uq_access_requests_pending_partner_email', 'access_requests', ['partner_id', 'email'], unique=True, postgresql_where=sa.text("status = 'pending'"))
    op.create_table('investor_attributions',
    sa.Column('investor_id', sa.Uuid(), nullable=False),
    sa.Column('partner_id', sa.Uuid(), nullable=False),
    sa.Column('source', sa.Enum('landing_page', 'invite', 'recommend_send', name='attribution_source'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['investor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['partner_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('investor_id')
    )
    op.create_index(op.f('ix_investor_attributions_partner_id'), 'investor_attributions', ['partner_id'], unique=False)
    op.create_table('partner_profiles',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('slug', sa.String(length=50), nullable=False),
    sa.Column('display_name', sa.String(length=100), nullable=False),
    sa.Column('bio', sa.Text(), server_default='', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id'),
    sa.UniqueConstraint('slug')
    )
    op.add_column('invites', sa.Column('access_request_id', sa.Uuid(), nullable=True))
    op.create_foreign_key('fk_invites_access_request_id', 'invites', 'access_requests', ['access_request_id'], ['id'])
    _backfill_partner_profiles()


def downgrade() -> None:
    op.drop_constraint('fk_invites_access_request_id', 'invites', type_='foreignkey')
    op.drop_column('invites', 'access_request_id')
    op.drop_table('partner_profiles')
    op.drop_index(op.f('ix_investor_attributions_partner_id'), table_name='investor_attributions')
    op.drop_table('investor_attributions')
    op.drop_index('uq_access_requests_pending_partner_email', table_name='access_requests', postgresql_where=sa.text("status = 'pending'"))
    op.drop_index(op.f('ix_access_requests_partner_id'), table_name='access_requests')
    op.drop_table('access_requests')
    sa.Enum(name='attribution_source').drop(op.get_bind())
    sa.Enum(name='access_request_status').drop(op.get_bind())


# A frozen copy of app.partners.slugify_name / pick_unique_slug: migrations must not
# import app code, which keeps changing after this revision is written.
def _slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:50].rstrip("-")
    return slug if len(slug) >= 3 else "partner"


def _pick_unique(base: str, taken: set[str]) -> str:
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f"-{n}"
        candidate = base[: 50 - len(suffix)].rstrip("-") + suffix
        if candidate not in taken:
            return candidate
        n += 1


def _backfill_partner_profiles() -> None:
    bind = op.get_bind()
    partners = bind.execute(
        sa.text("SELECT id, name FROM users WHERE role = 'partner' ORDER BY created_at")
    ).all()
    taken: set[str] = set()
    for user_id, name in partners:
        slug = _pick_unique(_slugify(name), taken)
        taken.add(slug)
        bind.execute(
            sa.text(
                "INSERT INTO partner_profiles (user_id, slug, display_name) "
                "VALUES (:user_id, :slug, :name)"
            ),
            {"user_id": user_id, "slug": slug, "name": name},
        )
