"""Persist one automatic search schedule per profile."""
import sqlalchemy as sa
from alembic import op

revision = "2c4fa251c8cb"
down_revision = "49a9be1504f7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "search_schedules",
        sa.Column("profile_id", sa.String(120), primary_key=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("search_schedules")
