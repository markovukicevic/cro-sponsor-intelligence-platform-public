"""Add a profile-specific company directory independent of recent studies.

Revision ID: 3d8e1c74af30
Revises: 119ed4620d9c
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "3d8e1c74af30"
down_revision = "119ed4620d9c"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "directory_companies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile_id", sa.String(120), nullable=False),
        sa.Column("domain", sa.String(250), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=False),
        sa.Column("country", sa.String(100)),
        sa.Column("email", sa.String(300)),
        sa.Column("phone", sa.String(100)),
        sa.Column("address", sa.Text()),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("profile_id", "domain"),
    )
    op.create_index("ix_directory_companies_profile_id", "directory_companies", ["profile_id"])


def downgrade():
    op.drop_index("ix_directory_companies_profile_id", table_name="directory_companies")
    op.drop_table("directory_companies")
