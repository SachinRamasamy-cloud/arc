"""Persist allocation intentions, not provider inventory."""
from sqlalchemy import Column, String, Integer, BigInteger, JSON, ForeignKey, UniqueConstraint, CheckConstraint, Index
from foundation.database.base import Base
from foundation.clock import now
from foundation.ids import uid

class InfrastructureBudget(Base):
    __tablename__ = 'infrastructure_budgets'
    id = Column(String(48),primary_key=True,default=lambda:uid('ibg'))
    workspace_id = Column(ForeignKey('workspaces.id'),nullable=False)
    project_id = Column(ForeignKey('projects.id'),nullable=False)
    environment = Column(String(8),nullable=False)
    hourly_cap_microusd = Column(BigInteger,nullable=False)
    version = Column(Integer,nullable=False,default=1)
    updated_at = Column(BigInteger,nullable=False,default=now)
    __table_args__ = (
        UniqueConstraint('project_id','environment',name='uq_infra_budget_scope'),
        CheckConstraint("environment IN ('test','live') AND hourly_cap_microusd >= 0 AND version > 0",name='ck_infra_budget'),
    )

class AllocationBatch(Base):
    __tablename__ = 'infrastructure_allocations'
    id = Column(String(48),primary_key=True,default=lambda:uid('ial'))
    workspace_id = Column(ForeignKey('workspaces.id'),nullable=False)
    project_id = Column(ForeignKey('projects.id'),nullable=False)
    environment = Column(String(8),nullable=False)
    request_key = Column(String(80),nullable=False)
    fingerprint = Column(String(64),nullable=False)
    blueprint_revision = Column(Integer,nullable=True)
    created_at = Column(BigInteger,nullable=False,default=now)
    __table_args__ = (
        UniqueConstraint('project_id','environment','request_key',name='uq_infra_allocation_key'),
        CheckConstraint("environment IN ('test','live') AND (blueprint_revision IS NULL OR blueprint_revision > 0)",name='ck_infra_allocation_scope'),
        Index('ix_infra_allocation_scope_time','workspace_id','project_id','environment','created_at'),
    )

class AllocationItem(Base):
    __tablename__ = 'infrastructure_allocation_items'
    id = Column(String(48),primary_key=True,default=lambda:uid('iri'))
    batch_id = Column(ForeignKey('infrastructure_allocations.id'),nullable=False)
    ordinal = Column(Integer,nullable=False)
    kind = Column(String(24),nullable=False)
    spec = Column(JSON,nullable=False)
    units = Column(Integer,nullable=False)
    hourly_microusd = Column(BigInteger,nullable=False)
    released_at = Column(BigInteger,nullable=True)
    __table_args__ = (
        UniqueConstraint('batch_id','ordinal',name='uq_infra_item_ordinal'),
        CheckConstraint("units BETWEEN 1 AND 32 AND hourly_microusd BETWEEN 0 AND 100000000 AND ordinal >= 0",name='ck_infra_item_quote'),
        Index('ix_infra_item_batch_release','batch_id','released_at'),
    )
