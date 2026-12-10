"""Add the reusable asset library table

Revision ID: 0004_assets
Revises: 0003_orchestration
Create Date: 2024-01-04 00:00:00

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_assets"
down_revision = "0003_orchestration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("asset_id", sa.String(length=64), unique=True, index=True, nullable=False),
        sa.Column("type", sa.String(length=32), index=True, nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("file", sa.Text(), nullable=False),
        sa.Column("license", sa.String(length=128), nullable=False),
        sa.Column("scene_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), index=True, nullable=False),
        sa.Column("input_hash", sa.String(length=128), index=True, nullable=False),
        sa.Column("sha256", sa.String(length=128)),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("error", sa.Text()),
        sa.Column("origin_job_id", sa.String(length=64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("assets")
