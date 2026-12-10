"""Add stage/scene checkpoint records and worker coordination columns

Revision ID: 0003_orchestration
Revises: 0002_job_spec
Create Date: 2024-01-03 00:00:00

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_orchestration"
down_revision = "0002_job_spec"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"))
    op.add_column("jobs", sa.Column("next_attempt_at", sa.DateTime(timezone=True)))
    op.add_column("jobs", sa.Column("claimed_by", sa.String(length=128)))
    op.add_column("jobs", sa.Column("heartbeat_at", sa.DateTime(timezone=True)))
    op.add_column("jobs", sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default="false"))
    op.create_table(
        "job_stages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("job_id", sa.String(length=64), index=True, nullable=False),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), index=True, nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("input_hash", sa.String(length=128)),
        sa.Column("output_file", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "job_scenes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("job_id", sa.String(length=64), index=True, nullable=False),
        sa.Column("scene_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), index=True, nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("input_hash", sa.String(length=128)),
        sa.Column("renderer", sa.String(length=64)),
        sa.Column("output_file", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("job_scenes")
    op.drop_table("job_stages")
    for column in (
        "cancel_requested", "heartbeat_at", "claimed_by",
        "next_attempt_at", "max_attempts",
    ):
        op.drop_column("jobs", column)
