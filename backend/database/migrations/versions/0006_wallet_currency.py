"""Explicit wallet denomination; never convert an unidentified paid balance."""
from alembic import op
import sqlalchemy as sa

revision = '0006_wallet_currency'
down_revision = '0005_infra_allocations'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('wallets', sa.Column('currency', sa.String(3), nullable=True))
    # Test funds have no cash value. Their existing numeric denomination is preserved.
    op.execute("UPDATE wallets SET currency='usd' WHERE environment='test'")
    # Only empty live wallets with no historical financial evidence can be marked automatically.
    op.execute("""UPDATE wallets SET currency='usd'
        WHERE environment='live' AND balance_milli=0 AND held_milli=0 AND spent_milli=0
        AND NOT EXISTS (SELECT 1 FROM credit_ledger l WHERE l.workspace_id=wallets.workspace_id AND l.environment='live')
        AND NOT EXISTS (SELECT 1 FROM payments p WHERE p.workspace_id=wallets.workspace_id)
        AND NOT EXISTS (SELECT 1 FROM allowances a WHERE a.workspace_id=wallets.workspace_id)
        AND NOT EXISTS (SELECT 1 FROM usage_events u WHERE u.workspace_id=wallets.workspace_id AND u.environment='live')
        AND NOT EXISTS (SELECT 1 FROM storage_statements s WHERE s.workspace_id=wallets.workspace_id AND s.environment='live')
        AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.workspace_id=wallets.workspace_id AND j.environment='live')
        AND NOT EXISTS (SELECT 1 FROM workspaces w WHERE w.id=wallets.workspace_id AND w.subscription_id IS NOT NULL)
    """)

def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM payments WHERE kind='wallet_topup'")).scalar():
        raise RuntimeError('Refusing to discard monetary wallet denomination after wallet top-ups.')
    with op.batch_alter_table('wallets') as batch:
        batch.drop_column('currency')
