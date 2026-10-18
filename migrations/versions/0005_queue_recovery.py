"""Preserve analysis history while extending the queue lifecycle."""
from alembic import op
import sqlalchemy as sa

revision='0005'
down_revision='0004'
branch_labels=None
depends_on=None


def upgrade():
    # Keep FK enforcement ON. Reinsert the same parents before this transaction commits.
    op.execute('PRAGMA defer_foreign_keys=ON')
    op.execute('CREATE TEMP TABLE queue_job_backup AS SELECT * FROM analysis_jobs')
    op.drop_table('analysis_jobs')
    op.create_table('analysis_jobs',
        sa.Column('sequence',sa.Integer(),primary_key=True,autoincrement=True),
        sa.Column('id',sa.String(36),unique=True,nullable=False),
        sa.Column('version_id',sa.String(36),nullable=False),sa.Column('scope',sa.String(16),nullable=False),
        sa.Column('owner_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('request_key',sa.String(100),nullable=False),sa.Column('status',sa.String(16),nullable=False),
        sa.Column('rule_version',sa.String(40),nullable=False),sa.Column('context',sa.JSON(),nullable=False),
        sa.Column('created_at',sa.Integer(),nullable=False),sa.Column('started_at',sa.Integer()),
        sa.Column('finished_at',sa.Integer()),sa.Column('failure_code',sa.String(40)),sa.Column('fingerprint',sa.String(64)),
        sa.Column('retry_of_id',sa.String(36)),
        sa.Column('batch_size',sa.Integer()),sa.Column('published_at',sa.Integer()),
        sa.UniqueConstraint('id','scope'),sa.UniqueConstraint('owner_id','scope','request_key'),
        sa.CheckConstraint("status IN ('queued','running','completed','failed','cancelled')"),
        sa.ForeignKeyConstraint(['retry_of_id','scope'],['analysis_jobs.id','analysis_jobs.scope']),
        sa.ForeignKeyConstraint(['version_id','scope'],['data_versions.id','data_versions.scope']))
    op.create_index('ix_analysis_jobs_scope','analysis_jobs',['scope'])
    op.create_index('uq_analysis_version_scope','analysis_jobs',['id','version_id','scope'],unique=True)
    columns='sequence,id,version_id,scope,owner_id,request_key,status,rule_version,context,created_at,started_at,finished_at,failure_code,fingerprint'
    op.execute(f"INSERT INTO analysis_jobs ({columns},published_at) SELECT {columns},CASE WHEN status='completed' THEN finished_at ELSE NULL END FROM queue_job_backup")
    op.execute('DROP TABLE queue_job_backup')
    op.create_table('analysis_batches',
        sa.Column('analysis_id',sa.String(36),primary_key=True),sa.Column('number',sa.Integer(),primary_key=True),
        sa.Column('scope',sa.String(16),nullable=False),sa.Column('sku_count',sa.Integer(),nullable=False),
        sa.Column('finished_at',sa.Integer(),nullable=False),
        sa.ForeignKeyConstraint(['analysis_id','scope'],['analysis_jobs.id','analysis_jobs.scope']))
    op.create_table('worker_heartbeat',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('instance_id',sa.String(36),nullable=False),sa.Column('started_at',sa.Float(),nullable=False),
        sa.Column('heartbeat_at',sa.Float(),nullable=False),sa.Column('stopped_at',sa.Float()),sa.CheckConstraint('id = 1'))
    if op.get_bind().exec_driver_sql('PRAGMA foreign_key_check').fetchall():
        raise RuntimeError('Queue migration must retain all history references')


def downgrade():
    raise RuntimeError('Destructive rollback requires a separately reviewed recovery procedure')
