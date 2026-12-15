"""Move existing five-day schedules to seven-day cadence.

Revision ID: 71bb77a71230
Revises: 2c4fa251c8cb
"""
from alembic import op

revision = "71bb77a71230"
down_revision = "2c4fa251c8cb"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE search_schedules SET next_run_at = next_run_at + INTERVAL '2 days'")


def downgrade():
    op.execute("UPDATE search_schedules SET next_run_at = next_run_at - INTERVAL '2 days'")
