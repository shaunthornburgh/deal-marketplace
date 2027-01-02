"""Structured multi-scenario analysis on deals (feature 17)

Revision ID: 0013
Revises: 0012
Create Date: 2027-01-02 10:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0013'
down_revision: Union[str, None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing deals keep no structured analysis; their analysis_summary stays as it is.
    op.add_column('deals', sa.Column('analysis', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('deals', 'analysis')
