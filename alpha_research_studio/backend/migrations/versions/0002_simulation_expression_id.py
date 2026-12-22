"""simulation expression id and symbol count

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05 21:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("simulations") as batch:
        batch.add_column(sa.Column("expression_id", sa.String(length=16), nullable=True))
        batch.add_column(sa.Column("n_symbols", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("simulations") as batch:
        batch.drop_column("n_symbols")
        batch.drop_column("expression_id")
