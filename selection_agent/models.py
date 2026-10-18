from sqlalchemy import Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint, String, JSON, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('selector', 'supervisor')"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String(16))
    is_test_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)


class ScopeGrant(Base):
    __tablename__ = "scope_grants"
    __table_args__ = (CheckConstraint("scope IN ('formal', 'test')"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    scope: Mapped[str] = mapped_column(String(16), primary_key=True)


class LoginSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "scope"], ["scope_grants.user_id", "scope_grants.scope"]),
    )
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    scope: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[int] = mapped_column()


class DataVersion(Base):
    __tablename__ = "data_versions"
    __table_args__ = (CheckConstraint("scope IN ('formal', 'test')"),
                      UniqueConstraint("id", "scope"),
                      CheckConstraint("status IN ('receiving','queued','validating','ready','invalid','interrupted','failed')"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope: Mapped[str] = mapped_column(String(16), index=True)
    uploader_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16))
    contract_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[int] = mapped_column()
    received_at: Mapped[int | None] = mapped_column()
    started_at: Mapped[int | None] = mapped_column()
    finished_at: Mapped[int | None] = mapped_column()
    failure_code: Mapped[str | None] = mapped_column(String(40))


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (ForeignKeyConstraint(["version_id", "scope"], ["data_versions.id", "data_versions.scope"]),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    version_id: Mapped[str] = mapped_column(String(36), index=True)
    scope: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(16))
    expected_size: Mapped[int] = mapped_column()
    received_size: Mapped[int] = mapped_column(default=0)
    sha256: Mapped[str | None] = mapped_column(String(64))
    complete: Mapped[bool] = mapped_column(Boolean, default=False)
    receiving: Mapped[bool] = mapped_column(Boolean, default=False)


class InputRecord(Base):
    __tablename__ = "input_records"
    __table_args__ = (ForeignKeyConstraint(["version_id", "scope"], ["data_versions.id", "data_versions.scope"]),
                      UniqueConstraint("version_id", "group", "ordinal"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    version_id: Mapped[str] = mapped_column(String(36), index=True)
    scope: Mapped[str] = mapped_column(String(16))
    group: Mapped[str] = mapped_column(String(16))
    ordinal: Mapped[int] = mapped_column()
    values: Mapped[dict] = mapped_column(JSON)
    location: Mapped[dict] = mapped_column(JSON)


class ValidationReport(Base):
    __tablename__ = "validation_reports"
    __table_args__ = (ForeignKeyConstraint(["version_id", "scope"], ["data_versions.id", "data_versions.scope"]),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    version_id: Mapped[str] = mapped_column(String(36), index=True)
    scope: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[int] = mapped_column()
    context: Mapped[dict] = mapped_column(JSON)
    issues: Mapped[list] = mapped_column(JSON)


class AnalysisJob(Base):
    __tablename__ = 'analysis_jobs'
    __table_args__ = (
        ForeignKeyConstraint(['version_id', 'scope'], ['data_versions.id', 'data_versions.scope']),
        UniqueConstraint('id', 'scope'), UniqueConstraint('owner_id', 'scope', 'request_key'),
        CheckConstraint("status IN ('queued','running','completed','failed')"),
    )
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(36), unique=True)
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    request_key: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[str] = mapped_column(String(40))
    context: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[int] = mapped_column()
    started_at: Mapped[int | None] = mapped_column()
    finished_at: Mapped[int | None] = mapped_column()
    failure_code: Mapped[str | None] = mapped_column(String(40))
    fingerprint: Mapped[str | None] = mapped_column(String(64))


class AnalysisResult(Base):
    __tablename__ = 'analysis_results'
    __table_args__ = (ForeignKeyConstraint(['analysis_id', 'scope'], ['analysis_jobs.id', 'analysis_jobs.scope']),)
    analysis_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sku: Mapped[str] = mapped_column(String, primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))
    rank_7: Mapped[int | None] = mapped_column()
    rank_30: Mapped[int | None] = mapped_column()
    summary: Mapped[dict] = mapped_column(JSON)
    detail: Mapped[dict] = mapped_column(JSON)
