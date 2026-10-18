from sqlalchemy import Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint, String, JSON, UniqueConstraint, Index, text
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
                      UniqueConstraint("version_id", "group", "ordinal"),
                      Index('uq_input_record_version_scope', 'id', 'version_id', 'scope', unique=True))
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
        ForeignKeyConstraint(['retry_of_id','scope'],['analysis_jobs.id','analysis_jobs.scope']),
        CheckConstraint("status IN ('queued','running','completed','failed','cancelled')"),
        Index('uq_analysis_version_scope', 'id', 'version_id', 'scope', unique=True),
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
    retry_of_id: Mapped[str | None] = mapped_column(String(36))
    batch_size: Mapped[int | None] = mapped_column()
    published_at: Mapped[int | None] = mapped_column()


class AnalysisBatch(Base):
    __tablename__ = 'analysis_batches'
    __table_args__ = (ForeignKeyConstraint(['analysis_id','scope'],['analysis_jobs.id','analysis_jobs.scope']),)
    analysis_id: Mapped[str] = mapped_column(String(36),primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))
    sku_count: Mapped[int] = mapped_column()
    finished_at: Mapped[int] = mapped_column()


class AnalysisScenario(Base):
    __tablename__ = 'analysis_scenarios'
    __table_args__ = (
        ForeignKeyConstraint(['analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        ForeignKeyConstraint(['parent_analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        ForeignKeyConstraint(['target_input_id','version_id','scope'], ['input_records.id','input_records.version_id','input_records.scope']),
    )
    analysis_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parent_analysis_id: Mapped[str] = mapped_column(String(36))
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16))
    target_input_id: Mapped[str] = mapped_column(String(36))
    sku: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    actor_name: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[int] = mapped_column()


class WorkerHeartbeat(Base):
    __tablename__ = 'worker_heartbeat'
    __table_args__ = (CheckConstraint('id = 1'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    instance_id: Mapped[str] = mapped_column(String(36))
    started_at: Mapped[float] = mapped_column()
    heartbeat_at: Mapped[float] = mapped_column()
    stopped_at: Mapped[float | None] = mapped_column()


class AnalysisResult(Base):
    __tablename__ = 'analysis_results'
    __table_args__ = (ForeignKeyConstraint(['analysis_id', 'scope'], ['analysis_jobs.id', 'analysis_jobs.scope']),
                     Index('uq_result_sku_scope', 'analysis_id', 'sku', 'scope', unique=True))
    analysis_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sku: Mapped[str] = mapped_column(String, primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))
    rank_7: Mapped[int | None] = mapped_column()
    rank_30: Mapped[int | None] = mapped_column()
    summary: Mapped[dict] = mapped_column(JSON)
    detail: Mapped[dict] = mapped_column(JSON)


class SourceReview(Base):
    __tablename__ = 'source_reviews'
    __table_args__ = (
        ForeignKeyConstraint(['source_record_id','version_id','scope'], ['input_records.id','input_records.version_id','input_records.scope']),
        UniqueConstraint('id','source_record_id','version_id','scope'),
        CheckConstraint("status IN ('pending','reviewed','insufficient','conflict')"),
    )
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(36), unique=True)
    source_record_id: Mapped[str] = mapped_column(String(36), index=True)
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    actor_name: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(16))
    test_owner: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(16))
    method: Mapped[str] = mapped_column(String)
    evidence: Mapped[dict] = mapped_column(JSON)
    conclusion: Mapped[str] = mapped_column(String)
    limitations: Mapped[str] = mapped_column(String)
    contains_simulated: Mapped[bool] = mapped_column(Boolean)


class CandidateSubmission(Base):
    __tablename__ = 'candidate_submissions'
    __table_args__ = (
        UniqueConstraint('id','scope'), UniqueConstraint('id','version_id','scope'),
        ForeignKeyConstraint(['analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        ForeignKeyConstraint(['analysis_id','sku','scope'], ['analysis_results.analysis_id','analysis_results.sku','analysis_results.scope']),
        ForeignKeyConstraint(['previous_id','scope'], ['candidate_submissions.id','candidate_submissions.scope']),
        CheckConstraint("status IN ('pending','withdrawn','accepted','rejected')"),
        CheckConstraint('window IN (7,30)'),
        CheckConstraint("recommendation_type IN ('listed','new')"),
        Index('uq_pending_candidate', 'analysis_id','sku', unique=True, sqlite_where=text("status = 'pending'")),
    )
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(36), unique=True)
    analysis_id: Mapped[str] = mapped_column(String(36))
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16), index=True)
    sku: Mapped[str] = mapped_column(String)
    window: Mapped[int] = mapped_column()
    recommendation_type: Mapped[str] = mapped_column(String(16))
    submitter_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(16))
    previous_id: Mapped[str | None] = mapped_column(String(36))
    contains_simulated: Mapped[bool] = mapped_column(Boolean)


class SubmissionEvent(Base):
    __tablename__ = 'submission_events'
    __table_args__ = (
        UniqueConstraint('id','version_id','scope'),
        ForeignKeyConstraint(['submission_id','version_id','scope'], ['candidate_submissions.id','candidate_submissions.version_id','candidate_submissions.scope']),
        CheckConstraint("kind IN ('submitted','withdrawn','accepted','rejected')"),
        CheckConstraint("kind NOT IN ('accepted','rejected') OR length(trim(reason)) > 0"),
    )
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(36), unique=True)
    submission_id: Mapped[str] = mapped_column(String(36), index=True)
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    actor_name: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(16))
    test_owner: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(String)


class EventReview(Base):
    __tablename__ = 'event_reviews'
    __table_args__ = (
        ForeignKeyConstraint(['event_id','version_id','scope'], ['submission_events.id','submission_events.version_id','submission_events.scope']),
        ForeignKeyConstraint(['review_id','source_record_id','version_id','scope'], ['source_reviews.id','source_reviews.source_record_id','source_reviews.version_id','source_reviews.scope']),
    )
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_record_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    review_id: Mapped[str] = mapped_column(String(36))
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16))


class CommandReceipt(Base):
    __tablename__ = 'command_receipts'
    __table_args__ = (CheckConstraint("scope IN ('formal','test')"),)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), primary_key=True)
    scope: Mapped[str] = mapped_column(String(16), primary_key=True)
    request_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    operation: Mapped[str] = mapped_column(String(32))
    signature: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[int] = mapped_column()


class AiRequest(Base):
    __tablename__ = 'ai_requests'
    __table_args__ = (
        ForeignKeyConstraint(['analysis_id','version_id','scope'], ['analysis_jobs.id','analysis_jobs.version_id','analysis_jobs.scope']),
        ForeignKeyConstraint(['retry_of_id','analysis_id','scope'], ['ai_requests.id','ai_requests.analysis_id','ai_requests.scope']),
        UniqueConstraint('id','analysis_id','scope'), UniqueConstraint('actor_id','scope','request_key'),
        CheckConstraint("status IN ('queued','running','completed','failed')"),
        CheckConstraint("language IN ('zh','en')"), CheckConstraint("provider_kind IN ('disabled','stub','glm')"),
        Index('uq_ai_running', 'status', unique=True, sqlite_where=text("status = 'running'")),
    )
    sequence: Mapped[int] = mapped_column(primary_key=True,autoincrement=True)
    id: Mapped[str] = mapped_column(String(36),unique=True)
    analysis_id: Mapped[str] = mapped_column(String(36),index=True)
    version_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    actor_name: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(100))
    language: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(16))
    provider_kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[float] = mapped_column()
    started_at: Mapped[float | None] = mapped_column()
    finished_at: Mapped[float | None] = mapped_column()
    failure_code: Mapped[str | None] = mapped_column(String(40))
    retry_of_id: Mapped[str | None] = mapped_column(String(36))
    selection: Mapped[dict] = mapped_column(JSON)
    request_body: Mapped[dict] = mapped_column(JSON)
    sent_body: Mapped[dict | None] = mapped_column(JSON)
    evidence_map: Mapped[dict] = mapped_column(JSON)
    answer: Mapped[dict | None] = mapped_column(JSON)
