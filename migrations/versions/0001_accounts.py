"""Accounts, scope grants and persistent sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("username", sa.String(64), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("is_test_owner", sa.Boolean(), nullable=False),
        sa.Column("disabled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("role IN ('selector', 'supervisor')"),
    )
    op.create_table("scope_grants",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("scope", sa.String(16), primary_key=True),
        sa.CheckConstraint("scope IN ('formal', 'test')"),
    )
    op.create_table("sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("expires_at", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id", "scope"], ["scope_grants.user_id", "scope_grants.scope"]),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])


def downgrade():
    raise RuntimeError("Destructive rollback requires a separately reviewed recovery procedure")
