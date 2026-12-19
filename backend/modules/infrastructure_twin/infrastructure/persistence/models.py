from sqlalchemy import Column, String, Integer, BigInteger, JSON, ForeignKey, UniqueConstraint, CheckConstraint
from foundation.database.base import Base
from foundation.clock import now
from foundation.ids import uid

class BlueprintRevision(Base):
    __tablename__ = "infrastructure_blueprints"
    id = Column(String(48), primary_key=True, default=lambda:uid("bpr"))
    workspace_id = Column(ForeignKey("workspaces.id"), nullable=False)
    project_id = Column(ForeignKey("projects.id"), nullable=False)
    environment = Column(String(8), nullable=False)
    revision = Column(Integer, nullable=False)
    graph = Column(JSON, nullable=False)
    created_at = Column(BigInteger, nullable=False, default=now)
    __table_args__ = (
        UniqueConstraint("project_id", "environment", "revision", name="uq_twin_project_env_revision"),
        CheckConstraint("revision > 0 AND environment IN ('test','live')", name="ck_twin_scope"),
    )
