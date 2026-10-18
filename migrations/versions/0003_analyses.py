"""Fixed existing-product analysis queue and atomically published results."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('analysis_jobs',
        sa.Column('sequence', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('id', sa.String(36), unique=True, nullable=False),
        sa.Column('version_id', sa.String(36), nullable=False),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('request_key', sa.String(100), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('rule_version', sa.String(40), nullable=False),
        sa.Column('context', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.Integer()), sa.Column('finished_at', sa.Integer()),
        sa.Column('failure_code', sa.String(40)), sa.Column('fingerprint', sa.String(64)),
        sa.UniqueConstraint('id', 'scope'), sa.UniqueConstraint('owner_id', 'scope', 'request_key'),
        sa.CheckConstraint("status IN ('queued','running','completed','failed')"),
        sa.ForeignKeyConstraint(['version_id', 'scope'], ['data_versions.id', 'data_versions.scope']))
    op.create_index('ix_analysis_jobs_scope', 'analysis_jobs', ['scope'])
    op.create_table('analysis_results',
        sa.Column('analysis_id', sa.String(36), primary_key=True),
        sa.Column('sku', sa.String(), primary_key=True),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('rank_7', sa.Integer()), sa.Column('rank_30', sa.Integer()),
        sa.Column('summary', sa.JSON(), nullable=False), sa.Column('detail', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['analysis_id', 'scope'], ['analysis_jobs.id', 'analysis_jobs.scope']))


def downgrade():
    raise RuntimeError('Destructive rollback requires a separately reviewed recovery procedure')
