"""Allow registry-derived company directory entries and record classification.

Revision ID: 54bd0c8e910f
Revises: 3d8e1c74af30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "54bd0c8e910f"
down_revision = "3d8e1c74af30"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("directory_companies", "domain", nullable=True)
    op.alter_column("directory_companies", "website_url", nullable=True)
    op.add_column("directory_companies", sa.Column("sponsor_id", postgresql.UUID(as_uuid=True)))
    op.add_column("directory_companies", sa.Column("origin", sa.String(30), nullable=False, server_default="official_website"))
    op.create_foreign_key("fk_directory_companies_sponsor_id", "directory_companies", "sponsors", ["sponsor_id"], ["id"])
    op.create_unique_constraint("uq_directory_companies_profile_sponsor", "directory_companies", ["profile_id", "sponsor_id"])
    op.create_table(
        "directory_classifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile_id", sa.String(120), nullable=False),
        sa.Column("sponsor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sponsors.id"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("profile_id", "sponsor_id"),
    )
    op.create_index("ix_directory_classifications_profile_id", "directory_classifications", ["profile_id"])


def downgrade():
    op.drop_index("ix_directory_classifications_profile_id", table_name="directory_classifications")
    op.drop_table("directory_classifications")
    op.drop_constraint("uq_directory_companies_profile_sponsor", "directory_companies", type_="unique")
    op.drop_constraint("fk_directory_companies_sponsor_id", "directory_companies", type_="foreignkey")
    op.drop_column("directory_companies", "origin")
    op.drop_column("directory_companies", "sponsor_id")
    op.alter_column("directory_companies", "website_url", nullable=False)
    op.alter_column("directory_companies", "domain", nullable=False)
