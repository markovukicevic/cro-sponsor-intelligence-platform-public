"""Persist one automatic company-country lookup attempt."""
import sqlalchemy as sa
from alembic import op

revision = "119ed4620d9c"
down_revision = "62048a507ab3"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("sponsors", sa.Column("country_lookup_status", sa.String(20), nullable=True))
    op.add_column("sponsors", sa.Column("country_lookup_started_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE sponsors SET country_lookup_status = 'done' WHERE country IS NOT NULL")

def downgrade():
    op.drop_column("sponsors", "country_lookup_started_at")
    op.drop_column("sponsors", "country_lookup_status")
