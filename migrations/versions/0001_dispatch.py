"""Create dispatch day and durable planning queue."""

import json

from alembic import op
import sqlalchemy as sa

from rescue.seed import new_day

revision = "0001"
down_revision = None


def upgrade():
    op.create_table("dispatch_days", sa.Column("id", sa.Integer(), primary_key=True),
                           sa.Column("state", sa.JSON(), nullable=False))
    op.create_table("planning_jobs", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("day_id", sa.Integer(), sa.ForeignKey("dispatch_days.id"), nullable=False),
                    sa.Column("revision", sa.Integer(), nullable=False),
                    sa.Column("status", sa.String(20), nullable=False),
                    sa.Column("snapshot", sa.JSON(), nullable=False))
    op.create_index("ix_planning_jobs_day_id", "planning_jobs", ["day_id"])
    op.create_index("ix_planning_jobs_status", "planning_jobs", ["status"])
    # Explicit JSON literal also supports generating offline migration SQL.
    payload = json.dumps(new_day()).replace("'", "''")
    op.execute("INSERT INTO dispatch_days (id, state) VALUES (1, '" + payload + "')")


def downgrade():
    op.drop_table("planning_jobs")
    op.drop_table("dispatch_days")
