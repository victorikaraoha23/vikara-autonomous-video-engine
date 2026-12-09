"""Initial schema: jobs and job_events

Revision ID: 0001_initial
Revises:
Create Date: 2024-01-01 00:00:00

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("idempotency_key", sa.String(length=128), unique=True, index=True),
        sa.Column("status", sa.String(length=32), index=True, nullable=False),
        sa.Column("stage", sa.String(length=64), index=True, nullable=False),
        sa.Column("progress", sa.Float(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("scenes", sa.JSON(), nullable=False),
        sa.Column("output_file", sa.Text()),
        sa.Column("output_checksum", sa.String(length=128)),
        sa.Column("error", sa.Text()),
        sa.Column("renderer_version", sa.String(length=64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_table(
        "job_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("job_id", sa.String(length=64), index=True, nullable=False),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.String(length=64)),
        sa.Column("status", sa.String(length=32)),
        sa.Column("detail", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("job_events")
    op.drop_table("jobs")
