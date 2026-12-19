"""Immutable infrastructure blueprint revisions.

Revision ID: 0004_infra_twin
Revises: 0003_usage_storage
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_infra_twin"
down_revision = "0003_usage_storage"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("infrastructure_blueprints",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("workspace_id", sa.String(48), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("project_id", sa.String(48), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("environment", sa.String(8), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("graph", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("project_id", "environment", "revision", name="uq_twin_project_env_revision"),
        sa.CheckConstraint("revision > 0 AND environment IN ('test','live')", name="ck_twin_scope"))

def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM infrastructure_blueprints")).scalar():
        raise RuntimeError("Refusing to discard saved blueprints; restore a reviewed backup.")
    op.drop_table("infrastructure_blueprints")
