"""Allow the pinned official provider, preserving all AI rows and self references."""
from alembic import op
import sqlalchemy as sa

revision='0008'
down_revision='0007'
branch_labels=None
depends_on=None


def upgrade():
    bind=op.get_bind()
    original=sa.Table('ai_requests',sa.MetaData(),autoload_with=bind)
    old_check=next(c for c in original.constraints if isinstance(c,sa.CheckConstraint)
        and str(c.sqltext)=="provider_kind IN ('disabled','stub')")
    original.constraints.remove(old_check)
    original.append_constraint(sa.CheckConstraint("provider_kind IN ('disabled','stub','glm')"))
    # No other table references ai_requests. Rename makes old self references stay
    # with the old table; the new table references itself, with FK checks left on.
    op.rename_table('ai_requests','ai_requests_0007')
    for index in original.indexes:
        op.drop_index(index.name,table_name='ai_requests_0007')
    original.create(bind)
    old=sa.Table('ai_requests_0007',sa.MetaData(),autoload_with=bind)
    names=[column.name for column in original.columns]
    bind.execute(original.insert().from_select(names,sa.select(*(old.c[name] for name in names))))
    op.drop_table('ai_requests_0007')
    if bind.exec_driver_sql('PRAGMA foreign_key_check').first() is not None:
        raise RuntimeError('AI provider migration failed foreign key validation')


def downgrade():
    raise RuntimeError('Model audit history cannot be deleted by downgrade')
