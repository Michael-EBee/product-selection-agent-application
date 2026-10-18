"""Add fixed manual scenarios without changing any historical table or row."""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('analysis_scenarios',
        sa.Column('analysis_id', sa.String(36), primary_key=True),
        sa.Column('parent_analysis_id', sa.String(36), nullable=False),
        sa.Column('version_id', sa.String(36), nullable=False),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('target_input_id', sa.String(36), nullable=False),
        sa.Column('sku', sa.String(), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('actor_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('actor_name', sa.String(64), nullable=False),
        sa.Column('created_at', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        sa.ForeignKeyConstraint(['parent_analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        sa.ForeignKeyConstraint(['target_input_id','version_id','scope'], ['input_records.id','input_records.version_id','input_records.scope']))


def downgrade():
    raise RuntimeError('Historical scenarios cannot be deleted by downgrade')
