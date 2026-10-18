"""Add isolated append-only AI requests; one global active request and fixed analysis links."""
from alembic import op
import sqlalchemy as sa

revision='0007'
down_revision='0006'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('ai_requests',
        sa.Column('sequence',sa.Integer(),primary_key=True,autoincrement=True),
        sa.Column('id',sa.String(36),nullable=False,unique=True),
        sa.Column('analysis_id',sa.String(36),nullable=False),sa.Column('version_id',sa.String(36),nullable=False),
        sa.Column('scope',sa.String(16),nullable=False),sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('actor_name',sa.String(64),nullable=False),sa.Column('request_key',sa.String(100),nullable=False),
        sa.Column('language',sa.String(2),nullable=False),sa.Column('status',sa.String(16),nullable=False),
        sa.Column('provider_kind',sa.String(16),nullable=False),sa.Column('created_at',sa.Float(),nullable=False),
        sa.Column('started_at',sa.Float()),sa.Column('finished_at',sa.Float()),sa.Column('failure_code',sa.String(40)),
        sa.Column('retry_of_id',sa.String(36)),sa.Column('selection',sa.JSON(),nullable=False),
        sa.Column('request_body',sa.JSON(),nullable=False),sa.Column('sent_body',sa.JSON()),
        sa.Column('evidence_map',sa.JSON(),nullable=False),sa.Column('answer',sa.JSON()),
        sa.ForeignKeyConstraint(['analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        sa.ForeignKeyConstraint(['retry_of_id','analysis_id','scope'], ['ai_requests.id','ai_requests.analysis_id','ai_requests.scope']),
        sa.UniqueConstraint('id','analysis_id','scope'),sa.UniqueConstraint('actor_id','scope','request_key'),
        sa.CheckConstraint("status IN ('queued','running','completed','failed')"),
        sa.CheckConstraint("language IN ('zh','en')"),sa.CheckConstraint("provider_kind IN ('disabled','stub')"))
    op.create_index('ix_ai_requests_analysis_id','ai_requests',['analysis_id'])
    op.create_index('uq_ai_running','ai_requests',['status'],unique=True,sqlite_where=sa.text("status = 'running'"))


def downgrade():
    raise RuntimeError('AI history cannot be deleted by downgrade')
