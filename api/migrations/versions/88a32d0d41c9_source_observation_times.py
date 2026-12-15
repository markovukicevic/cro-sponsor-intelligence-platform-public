"""Track observed creation and material changes without inventing history."""
import sqlalchemy as sa
from alembic import op

revision = "88a32d0d41c9"
down_revision = "71bb77a71230"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("source_records", sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("source_records", sa.Column("last_changed_at", sa.DateTime(timezone=True), nullable=True))

def downgrade():
    op.drop_column("source_records", "last_changed_at")
    op.drop_column("source_records", "first_observed_at")
