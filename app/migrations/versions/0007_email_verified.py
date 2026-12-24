"""Record when a user confirmed their email address.

Revision ID: 0007_email_verified
Revises: plot_history
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_email_verified"
down_revision = "plot_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "email_verified_at")
