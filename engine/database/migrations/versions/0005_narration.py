"""Add narration_script to jobs for audio production.

Revision ID: 0005_narration
Revises: 0004_assets
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_narration"
down_revision = "0004_assets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("narration_script", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "narration_script")
