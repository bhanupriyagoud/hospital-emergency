"""Add must_change_password flag to users for secure initial admin onboarding.

Revision ID: 0010_must_change_password
Revises: 0009_patient_documents
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0010_must_change_password"
down_revision: str | None = "0009_patient_documents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
