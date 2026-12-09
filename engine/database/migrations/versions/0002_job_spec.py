"""Add spec column to jobs

Revision ID: 0002_job_spec
Revises: 0001_initial
Create Date: 2024-01-02 00:00:00

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_job_spec"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("spec", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "spec")
