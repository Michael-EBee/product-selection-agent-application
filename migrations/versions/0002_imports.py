"""Immutable import versions, scoped records, originals and separate reports."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('data_versions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('uploader_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('contract_version', sa.String(32), nullable=False),
        *[sa.Column(n, sa.Integer(), nullable=n != 'created_at') for n in
          ('created_at', 'received_at', 'started_at', 'finished_at')],
        sa.Column('failure_code', sa.String(40)),
        sa.UniqueConstraint('id', 'scope'),
        sa.CheckConstraint("scope IN ('formal', 'test')"),
        sa.CheckConstraint("status IN ('receiving','queued','validating','ready','invalid','interrupted','failed')"))
    op.create_index('ix_data_versions_scope', 'data_versions', ['scope'])
    op.create_table('attachments',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('version_id', sa.String(36), nullable=False),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('expected_size', sa.Integer(), nullable=False),
        sa.Column('received_size', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(64)),
        sa.Column('complete', sa.Boolean(), nullable=False),
        sa.Column('receiving', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['version_id', 'scope'], ['data_versions.id', 'data_versions.scope']))
    op.create_index('ix_attachments_version_id', 'attachments', ['version_id'])
    op.create_table('input_records',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('version_id', sa.String(36), nullable=False),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('group', sa.String(16), nullable=False),
        sa.Column('ordinal', sa.Integer(), nullable=False),
        sa.Column('values', sa.JSON(), nullable=False),
        sa.Column('location', sa.JSON(), nullable=False),
        sa.UniqueConstraint('version_id', 'group', 'ordinal'),
        sa.ForeignKeyConstraint(['version_id', 'scope'], ['data_versions.id', 'data_versions.scope']))
    op.create_index('ix_input_records_version_id', 'input_records', ['version_id'])
    op.create_table('validation_reports',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('version_id', sa.String(36), nullable=False),
        sa.Column('scope', sa.String(16), nullable=False),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('created_at', sa.Integer(), nullable=False),
        sa.Column('context', sa.JSON(), nullable=False),
        sa.Column('issues', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['version_id', 'scope'], ['data_versions.id', 'data_versions.scope']))
    op.create_index('ix_validation_reports_version_id', 'validation_reports', ['version_id'])


def downgrade():
    raise RuntimeError('Destructive rollback requires a separately reviewed recovery procedure')
