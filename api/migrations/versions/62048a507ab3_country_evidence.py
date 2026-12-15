"""Persist source and extracted supporting passage for company country."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision = "62048a507ab3"
down_revision = "88a32d0d41c9"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("sponsors", sa.Column("country_evidence", postgresql.JSONB(), nullable=True))

def downgrade():
    op.drop_column("sponsors", "country_evidence")
