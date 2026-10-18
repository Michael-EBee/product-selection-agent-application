"""Append-only source reviews, candidate events and atomic command receipts."""
from alembic import op
import sqlalchemy as sa

revision='0004'
down_revision='0003'
branch_labels=None
depends_on=None


def actor_columns():
    return [sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('actor_name',sa.String(64),nullable=False),sa.Column('actor_role',sa.String(16),nullable=False),
        sa.Column('test_owner',sa.Boolean(),nullable=False),sa.Column('created_at',sa.Integer(),nullable=False)]


def upgrade():
    op.create_index('uq_input_record_version_scope','input_records',['id','version_id','scope'],unique=True)
    op.create_index('uq_analysis_version_scope','analysis_jobs',['id','version_id','scope'],unique=True)
    op.create_index('uq_result_sku_scope','analysis_results',['analysis_id','sku','scope'],unique=True)
    op.create_table('source_reviews',
        sa.Column('sequence',sa.Integer(),primary_key=True,autoincrement=True),
        sa.Column('id',sa.String(36),unique=True,nullable=False),
        sa.Column('source_record_id',sa.String(36),nullable=False),
        sa.Column('version_id',sa.String(36),nullable=False),sa.Column('scope',sa.String(16),nullable=False),
        *actor_columns(),sa.Column('status',sa.String(16),nullable=False),
        sa.Column('method',sa.String(),nullable=False),sa.Column('evidence',sa.JSON(),nullable=False),
        sa.Column('conclusion',sa.String(),nullable=False),sa.Column('limitations',sa.String(),nullable=False),
        sa.Column('contains_simulated',sa.Boolean(),nullable=False),
        sa.UniqueConstraint('id','source_record_id','version_id','scope'),
        sa.ForeignKeyConstraint(['source_record_id','version_id','scope'],['input_records.id','input_records.version_id','input_records.scope']),
        sa.CheckConstraint("status IN ('pending','reviewed','insufficient','conflict')"))
    op.create_index('ix_source_reviews_source_record_id','source_reviews',['source_record_id'])
    op.create_table('candidate_submissions',
        sa.Column('sequence',sa.Integer(),primary_key=True,autoincrement=True),
        sa.Column('id',sa.String(36),unique=True,nullable=False),
        sa.Column('analysis_id',sa.String(36),nullable=False),sa.Column('version_id',sa.String(36),nullable=False),
        sa.Column('scope',sa.String(16),nullable=False),sa.Column('sku',sa.String(),nullable=False),
        sa.Column('window',sa.Integer(),nullable=False),sa.Column('recommendation_type',sa.String(16),nullable=False),
        sa.Column('submitter_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('created_at',sa.Integer(),nullable=False),sa.Column('status',sa.String(16),nullable=False),
        sa.Column('previous_id',sa.String(36)),sa.Column('contains_simulated',sa.Boolean(),nullable=False),
        sa.UniqueConstraint('id','scope'),sa.UniqueConstraint('id','version_id','scope'),
        sa.ForeignKeyConstraint(['analysis_id','version_id','scope'],['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        sa.ForeignKeyConstraint(['analysis_id','sku','scope'],['analysis_results.analysis_id','analysis_results.sku','analysis_results.scope']),
        sa.ForeignKeyConstraint(['previous_id','scope'],['candidate_submissions.id','candidate_submissions.scope']),
        sa.CheckConstraint("status IN ('pending','withdrawn','accepted','rejected')"),sa.CheckConstraint('window IN (7,30)'),
        sa.CheckConstraint("recommendation_type IN ('listed','new')"))
    op.create_index('ix_candidate_submissions_scope','candidate_submissions',['scope'])
    op.create_index('uq_pending_candidate','candidate_submissions',['analysis_id','sku'],unique=True,sqlite_where=sa.text("status = 'pending'"))
    op.create_table('submission_events',
        sa.Column('sequence',sa.Integer(),primary_key=True,autoincrement=True),
        sa.Column('id',sa.String(36),unique=True,nullable=False),
        sa.Column('submission_id',sa.String(36),nullable=False),sa.Column('version_id',sa.String(36),nullable=False),
        sa.Column('scope',sa.String(16),nullable=False),sa.Column('kind',sa.String(16),nullable=False),
        *actor_columns(),sa.Column('reason',sa.String(),nullable=False),
        sa.UniqueConstraint('id','version_id','scope'),
        sa.ForeignKeyConstraint(['submission_id','version_id','scope'],['candidate_submissions.id','candidate_submissions.version_id','candidate_submissions.scope']),
        sa.CheckConstraint("kind IN ('submitted','withdrawn','accepted','rejected')"),
        sa.CheckConstraint("kind NOT IN ('accepted','rejected') OR length(trim(reason)) > 0"))
    op.create_index('ix_submission_events_submission_id','submission_events',['submission_id'])
    op.create_table('event_reviews',
        sa.Column('event_id',sa.String(36),primary_key=True),sa.Column('source_record_id',sa.String(36),primary_key=True),
        sa.Column('review_id',sa.String(36),nullable=False),sa.Column('version_id',sa.String(36),nullable=False),
        sa.Column('scope',sa.String(16),nullable=False),
        sa.ForeignKeyConstraint(['event_id','version_id','scope'],['submission_events.id','submission_events.version_id','submission_events.scope']),
        sa.ForeignKeyConstraint(['review_id','source_record_id','version_id','scope'],['source_reviews.id','source_reviews.source_record_id','source_reviews.version_id','source_reviews.scope']))
    op.create_table('command_receipts',
        sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id'),primary_key=True),
        sa.Column('scope',sa.String(16),primary_key=True),sa.Column('request_key',sa.String(100),primary_key=True),
        sa.Column('operation',sa.String(32),nullable=False),sa.Column('signature',sa.String(64),nullable=False),
        sa.Column('result',sa.JSON(),nullable=False),sa.Column('created_at',sa.Integer(),nullable=False),
        sa.CheckConstraint("scope IN ('formal','test')"))
    for table in ('source_reviews','submission_events','event_reviews','command_receipts'):
        for operation in ('UPDATE','DELETE'):
            op.execute(f"CREATE TRIGGER {table}_no_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT, 'Append-only history'); END")
    op.execute("CREATE TRIGGER submission_terminal_immutable BEFORE UPDATE ON candidate_submissions WHEN OLD.status != 'pending' BEGIN SELECT RAISE(ABORT, 'Terminal submission is immutable'); END")
    op.execute("CREATE TRIGGER submission_no_delete BEFORE DELETE ON candidate_submissions BEGIN SELECT RAISE(ABORT, 'Submission history is retained'); END")


def downgrade():
    raise RuntimeError('Destructive rollback requires a separately reviewed recovery procedure')
