"""Independent persistent R2 resources; no Processing Files constraints."""
from sqlalchemy import BigInteger, Boolean, Column, ForeignKey, Index, String, UniqueConstraint, CheckConstraint, JSON
from foundation.database.base import Base
from foundation.clock import now

class StorageBucket(Base):
    __tablename__ = "storage_buckets"
    id = Column(String(48), primary_key=True)
    workspace_id = Column(ForeignKey("workspaces.id"), nullable=False)
    project_id = Column(ForeignKey("projects.id"), nullable=False)
    environment = Column(String(8), nullable=False)
    name = Column(String(63), nullable=False)
    active_name = Column(String(63))
    provider_account = Column(String(32), nullable=False)
    provider_name = Column(String(63), nullable=False, unique=True)
    state = Column(String(24), nullable=False, default="provisioning")
    price_version = Column(String(64), nullable=False)
    storage_rate = Column(BigInteger, nullable=False)
    class_a_rate = Column(BigInteger, nullable=False)
    class_b_rate = Column(BigInteger, nullable=False)
    created_at = Column(BigInteger, nullable=False, default=now)
    updated_at = Column(BigInteger, nullable=False, default=now)
    ready_at = Column(BigInteger)
    deleted_at = Column(BigInteger)
    checked_at = Column(BigInteger, nullable=False, default=0)
    reviewed_until = Column(BigInteger, nullable=False, default=0)
    __table_args__ = (
        UniqueConstraint("project_id", "environment", "active_name"),
        Index("ix_storage_buckets_scope", "workspace_id", "project_id", "environment"),
        Index("ix_storage_buckets_poll", "state", "checked_at"),
        CheckConstraint("storage_rate >= 0 AND class_a_rate >= 0 AND class_b_rate >= 0"),
    )

class StorageAccessKey(Base):
    __tablename__ = "storage_access_keys"
    id = Column(String(48), primary_key=True)
    bucket_id = Column(ForeignKey("storage_buckets.id"), nullable=False)
    label = Column(String(80), nullable=False)
    provider_token_id = Column(String(128), unique=True)
    permission = Column(String(16), nullable=False)
    state = Column(String(24), nullable=False, default="issuing")
    created_at = Column(BigInteger, nullable=False, default=now)
    expires_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False, default=now)
    __table_args__ = (Index("ix_storage_keys_bucket_state", "bucket_id", "state"),)

class StorageUsageSample(Base):
    __tablename__ = "storage_usage_samples"
    bucket_id = Column(ForeignKey("storage_buckets.id"), primary_key=True)
    observed_at = Column(BigInteger, primary_key=True)
    collected_at = Column(BigInteger, nullable=False)
    stored_bytes = Column(BigInteger, nullable=False)
    object_count = Column(BigInteger, nullable=False)
    pending_uploads = Column(BigInteger, nullable=False)
    window_start = Column(BigInteger, nullable=False)
    window_end = Column(BigInteger, nullable=False)
    operations = Column(JSON, nullable=False)
    bytes_uploaded = Column(BigInteger, nullable=False)
    bytes_downloaded = Column(BigInteger, nullable=False)

class StorageChargeDay(Base):
    __tablename__ = "storage_charge_days"
    bucket_id = Column(ForeignKey("storage_buckets.id"), primary_key=True)
    day = Column(BigInteger, primary_key=True)
    # Decimal digit text avoids SQLite floating conversion of huge byte-second totals.
    byte_seconds = Column(String(38), nullable=False)
    class_a = Column(BigInteger, nullable=False)
    class_b = Column(BigInteger, nullable=False)
    charge_quanta = Column(BigInteger, nullable=False)
    evidence = Column(String(160), nullable=False)
    reviewed_by = Column(String(48), nullable=False)
    created_at = Column(BigInteger, nullable=False, default=now)
    settled_at = Column(BigInteger)
    attempted_at = Column(BigInteger, nullable=False, default=0)
    __table_args__ = (
        Index("ix_storage_charges_pending", "settled_at", "attempted_at", "day"),
        CheckConstraint("class_a >= 0 AND class_b >= 0 AND charge_quanta >= 0"),
    )
