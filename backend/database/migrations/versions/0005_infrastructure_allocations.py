"""Planning budgets, allocation requests and immutable quote lines."""
from alembic import op
import sqlalchemy as sa

revision = '0005_infra_allocations'
down_revision = '0004_infra_twin'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('infrastructure_budgets',
        sa.Column('id',sa.String(48),primary_key=True),
        sa.Column('workspace_id',sa.String(48),sa.ForeignKey('workspaces.id'),nullable=False),
        sa.Column('project_id',sa.String(48),sa.ForeignKey('projects.id'),nullable=False),
        sa.Column('environment',sa.String(8),nullable=False),
        sa.Column('hourly_cap_microusd',sa.BigInteger(),nullable=False),
        sa.Column('version',sa.Integer(),nullable=False),
        sa.Column('updated_at',sa.BigInteger(),nullable=False),
        sa.UniqueConstraint('project_id','environment',name='uq_infra_budget_scope'),
        sa.CheckConstraint("environment IN ('test','live') AND hourly_cap_microusd >= 0 AND version > 0",name='ck_infra_budget'))
    op.create_table('infrastructure_allocations',
        sa.Column('id',sa.String(48),primary_key=True),
        sa.Column('workspace_id',sa.String(48),sa.ForeignKey('workspaces.id'),nullable=False),
        sa.Column('project_id',sa.String(48),sa.ForeignKey('projects.id'),nullable=False),
        sa.Column('environment',sa.String(8),nullable=False),
        sa.Column('request_key',sa.String(80),nullable=False),
        sa.Column('fingerprint',sa.String(64),nullable=False),
        sa.Column('blueprint_revision',sa.Integer(),nullable=True),
        sa.Column('created_at',sa.BigInteger(),nullable=False),
        sa.UniqueConstraint('project_id','environment','request_key',name='uq_infra_allocation_key'),
        sa.CheckConstraint("environment IN ('test','live') AND (blueprint_revision IS NULL OR blueprint_revision > 0)",name='ck_infra_allocation_scope'))
    op.create_index('ix_infra_allocation_scope_time','infrastructure_allocations',['workspace_id','project_id','environment','created_at'])
    op.create_table('infrastructure_allocation_items',
        sa.Column('id',sa.String(48),primary_key=True),
        sa.Column('batch_id',sa.String(48),sa.ForeignKey('infrastructure_allocations.id'),nullable=False),
        sa.Column('ordinal',sa.Integer(),nullable=False),
        sa.Column('kind',sa.String(24),nullable=False),
        sa.Column('spec',sa.JSON(),nullable=False),
        sa.Column('units',sa.Integer(),nullable=False),
        sa.Column('hourly_microusd',sa.BigInteger(),nullable=False),
        sa.Column('released_at',sa.BigInteger(),nullable=True),
        sa.UniqueConstraint('batch_id','ordinal',name='uq_infra_item_ordinal'),
        sa.CheckConstraint("units BETWEEN 1 AND 32 AND hourly_microusd BETWEEN 0 AND 100000000 AND ordinal >= 0",name='ck_infra_item_quote'))
    op.create_index('ix_infra_item_batch_release','infrastructure_allocation_items',['batch_id','released_at'])

def downgrade():
    for name in ('infrastructure_allocation_items','infrastructure_allocations','infrastructure_budgets'):
        if op.get_bind().execute(sa.text('SELECT COUNT(*) FROM '+name)).scalar():
            raise RuntimeError('Refusing to discard infrastructure allocation or budget history.')
    op.drop_table('infrastructure_allocation_items')
    op.drop_table('infrastructure_allocations')
    op.drop_table('infrastructure_budgets')
