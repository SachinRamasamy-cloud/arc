"""Persistent object storage, scoped credentials, analytics and reviewed charges."""
from alembic import op
import sqlalchemy as sa

revision = "0007_object_storage"
down_revision = "0006_wallet_currency"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("storage_buckets",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("workspace_id", sa.String(48), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("project_id", sa.String(48), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("environment", sa.String(8), nullable=False),
        sa.Column("name", sa.String(63), nullable=False),
        sa.Column("active_name", sa.String(63)),
        sa.Column("provider_account", sa.String(32), nullable=False),
        sa.Column("provider_name", sa.String(63), nullable=False, unique=True),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("price_version", sa.String(64), nullable=False),
        sa.Column("storage_rate", sa.BigInteger(), nullable=False),
        sa.Column("class_a_rate", sa.BigInteger(), nullable=False),
        sa.Column("class_b_rate", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.Column("ready_at", sa.BigInteger()),
        sa.Column("deleted_at", sa.BigInteger()),
        sa.Column("checked_at", sa.BigInteger(), nullable=False),
        sa.Column("reviewed_until", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("project_id", "environment", "active_name"),
        sa.CheckConstraint("storage_rate >= 0 AND class_a_rate >= 0 AND class_b_rate >= 0"))
    op.create_index("ix_storage_buckets_scope", "storage_buckets", ["workspace_id", "project_id", "environment"])
    op.create_index("ix_storage_buckets_poll", "storage_buckets", ["state", "checked_at"])
    op.create_table("storage_access_keys",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("bucket_id", sa.String(48), sa.ForeignKey("storage_buckets.id"), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("provider_token_id", sa.String(128), unique=True),
        sa.Column("permission", sa.String(16), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False))
    op.create_index("ix_storage_keys_bucket_state", "storage_access_keys", ["bucket_id", "state"])
    op.create_table("storage_usage_samples",
        sa.Column("bucket_id", sa.String(48), sa.ForeignKey("storage_buckets.id"), primary_key=True),
        sa.Column("observed_at", sa.BigInteger(), primary_key=True),
        sa.Column("collected_at", sa.BigInteger(), nullable=False),
        sa.Column("stored_bytes", sa.BigInteger(), nullable=False),
        sa.Column("object_count", sa.BigInteger(), nullable=False),
        sa.Column("pending_uploads", sa.BigInteger(), nullable=False),
        sa.Column("window_start", sa.BigInteger(), nullable=False),
        sa.Column("window_end", sa.BigInteger(), nullable=False),
        sa.Column("operations", sa.JSON(), nullable=False),
        sa.Column("bytes_uploaded", sa.BigInteger(), nullable=False),
        sa.Column("bytes_downloaded", sa.BigInteger(), nullable=False))
    op.create_table("storage_charge_days",
        sa.Column("bucket_id", sa.String(48), sa.ForeignKey("storage_buckets.id"), primary_key=True),
        sa.Column("day", sa.BigInteger(), primary_key=True),
        sa.Column("byte_seconds", sa.String(38), nullable=False),
        sa.Column("class_a", sa.BigInteger(), nullable=False),
        sa.Column("class_b", sa.BigInteger(), nullable=False),
        sa.Column("charge_quanta", sa.BigInteger(), nullable=False),
        sa.Column("evidence", sa.String(160), nullable=False),
        sa.Column("reviewed_by", sa.String(48), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("settled_at", sa.BigInteger()),
        sa.Column("attempted_at", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("class_a >= 0 AND class_b >= 0 AND charge_quanta >= 0"))
    op.create_index("ix_storage_charges_pending", "storage_charge_days", ["settled_at", "attempted_at", "day"])

def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM storage_buckets")).scalar():
        raise RuntimeError("Refusing to discard persistent storage ownership and financial history")
    op.drop_table("storage_charge_days")
    op.drop_table("storage_usage_samples")
    op.drop_table("storage_access_keys")
    op.drop_table("storage_buckets")
