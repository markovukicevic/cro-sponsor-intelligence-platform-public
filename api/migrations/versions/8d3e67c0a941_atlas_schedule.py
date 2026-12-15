"""Add independent monthly Company Atlas schedule."""
from alembic import op
import sqlalchemy as sa

revision = "8d3e67c0a941"
down_revision = "54bd0c8e910f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("atlas_schedules",
                    sa.Column("profile_id", sa.String(120), primary_key=True),
                    sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("atlas_schedules")
