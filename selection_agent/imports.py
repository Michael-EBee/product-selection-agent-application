"""Scoped upload protocol: manifest -> streamed private originals -> persistent validation queue."""
import hashlib
import io
import os
import shutil
import time
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path
from typing import Literal
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

import anyio
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from .import_contract import FIELDS, MAX_BYTES
from .models import DataVersion, Attachment, InputRecord, ValidationReport

Scope = Literal['formal', 'test']
Kind = Literal['products', 'sales', 'inventory', 'costs', 'sources', 'workbook', 'attachment']


class UploadFile(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=200)
    size: int = Field(ge=0)
    kind: Kind

    @field_validator('name')
    @classmethod
    def safe_name(cls, value):
        if any(c in value for c in '/\\:\x00\r\n') or value in {'.', '..'} or any(ord(c) < 32 for c in value):
            raise ValueError('Use a filename without path components')
        return value


class UploadManifest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    files: list[UploadFile] = Field(min_length=1, max_length=20)
    contract_version: Literal['selection-input-v1', 'selection-input-v2'] = 'selection-input-v1'


class FileView(BaseModel):
    id: str
    name: str
    kind: str
    expected_size: int
    received_size: int
    complete: bool
    sha256: str | None


class IssueView(BaseModel):
    code: str
    severity: str
    skus: list[str]
    field: str
    location: dict
    window: int | None = None


class DemandFactor(BaseModel):
    model_config = ConfigDict(extra='forbid')
    value: str = Field(pattern=r'^\d+(\.\d+)?$', max_length=100)
    basis: str = Field(min_length=1, max_length=4000)
    nature: Literal['simulated', 'plan']

    @field_validator('basis')
    @classmethod
    def nonblank_basis(cls, value):
        if not value.strip():
            raise ValueError('A factor needs an explicit basis')
        return value


class EvaluationContext(BaseModel):
    model_config = ConfigDict(extra='forbid')
    evaluation_date: date
    timezone: str = Field(max_length=100)
    skus: list[str] = Field(min_length=1, max_length=50000)
    history_sources: dict[str, list[str]]
    assumptions: dict[str, DemandFactor]

    @field_validator('evaluation_date')
    @classmethod
    def supported_date(cls, value):
        if not date(2, 1, 1) <= value <= date(9998, 12, 1):
            raise ValueError('Date must support 30 historical and future days')
        return value

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError('Unknown IANA timezone') from None
        return value


class ContextReportView(BaseModel):
    id: str
    version_id: str
    context: dict
    created_at: int
    issues: list[IssueView]


class VersionView(BaseModel):
    id: str
    scope: Scope
    uploader_id: str
    status: str
    contract_version: str
    created_at: int
    received_at: int | None
    started_at: int | None
    finished_at: int | None
    failure_code: str | None
    files: list[FileView]
    counts: dict[str, int]
    issues: list[IssueView]
    fingerprint: str | None
    deferred_skus: list[str]
    sources: list[dict]


class VersionPage(BaseModel):
    total: int
    versions: list[VersionView]


class RecordPage(BaseModel):
    total: int
    records: list[dict]


def attachment_path(settings, scope, version_id, file_id):
    # Every component here is a persisted server-generated UUID or constrained scope.
    return settings.data_dir.resolve() / 'private' / scope / version_id / file_id


def received_path(settings, scope, version_id, file_id):
    path = attachment_path(settings, scope, version_id, file_id)
    return path if path.is_file() else path.with_suffix('.part')


def version_view(session, version):
    files = session.scalars(select(Attachment).where(Attachment.version_id == version.id).order_by(Attachment.id)).all()
    report = session.scalar(select(ValidationReport).where(
        ValidationReport.version_id == version.id, ValidationReport.kind == 'static'))
    issues = report.issues if report else []
    counts = dict(session.execute(select(InputRecord.group, func.count()).where(
        InputRecord.version_id == version.id).group_by(InputRecord.group)).all())
    sources = session.scalars(select(InputRecord).where(InputRecord.version_id == version.id,
                                                       InputRecord.group == 'sources').order_by(InputRecord.ordinal)).all()
    return VersionView(
        **{k: getattr(version, k) for k in ('id', 'scope', 'uploader_id', 'status', 'contract_version',
             'created_at', 'received_at', 'started_at', 'finished_at', 'failure_code')},
        files=[FileView(**{k: getattr(f, k) for k in FileView.model_fields}) for f in files],
        counts=counts, issues=issues, fingerprint=report.context.get('fingerprint') if report else None,
        deferred_skus=sorted({s for p in issues if p['severity'] == 'sku' for s in p['skus']}),
        sources=[{'values': s.values, 'location': s.location, 'verification': 'pending'} for s in sources])


def recover_receivers(settings, database):
    """Single Web startup only: preserve partial bytes, never resume a half received version."""
    with database.write() as session:
        for version in session.scalars(select(DataVersion).where(DataVersion.status == 'receiving')):
            version.status, version.failure_code = 'interrupted', 'RECEIVE_INTERRUPTED'
            for f in session.scalars(select(Attachment).where(Attachment.version_id == version.id)):
                path = received_path(settings, version.scope, version.id, f.id)
                if path.is_file():
                    f.received_size = path.stat().st_size
                    with path.open('rb') as stream:
                        f.sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
                f.receiving = False


def register_import_routes(app, settings, database, authorize):
    def get_version(session, scope, version_id):
        version = session.get(DataVersion, version_id)
        if not version or version.scope != scope:
            raise HTTPException(404, 'not_found')
        return version

    def get_file(session, version, file_id):
        f = session.get(Attachment, file_id)
        if not f or f.version_id != version.id or f.scope != version.scope:
            raise HTTPException(404, 'not_found')
        return f

    @app.get('/api/workspaces/{scope}/templates/{name}', response_class=Response)
    def template(scope: Scope, name: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
        directory = Path(__file__).resolve().parent.parent / 'templates' / 'selection-v1'
        if name.startswith('mixed-'):
            name = name[6:]
            if name not in {'simulated.xlsx', 'simulated-csv.zip'}:
                raise HTTPException(404, 'not_found')
            directory = directory.parent / 'recommendations-demo'
        second_version = name.startswith('v2-')
        if second_version:
            directory = directory.parent / 'selection-v2'
            name = name[3:]
        if name == 'guide.md':
            guide = 'import-contract-v2.md' if second_version else 'import-contract-v1.md'
            return FileResponse(directory.parent.parent / 'docs' / guide, filename='field-contract.md', media_type='text/plain; charset=utf-8')
        if name in {'template.xlsx', 'simulated.xlsx'}:
            path = directory / 'blank' / name if name == 'template.xlsx' else directory / name
            return FileResponse(path, filename=name, media_type='application/octet-stream')
        if name not in {'csv.zip', 'simulated-csv.zip'}:
            raise HTTPException(404, 'not_found')
        directory = directory / 'blank' if name == 'csv.zip' else directory
        content = io.BytesIO()
        with ZipFile(content, 'w', ZIP_DEFLATED) as archive:
            for group in FIELDS:
                archive.write(directory / f'{group}.csv', f'{group}.csv')
            archive.write(directory.parent / 'README.md' if directory.name == 'blank' else directory / 'README.md', 'README.md')
            archive.write(Path(__file__).resolve().parent.parent / 'docs' / 'import-contract-v1.md', 'field-contract.md')
            if second_version:
                archive.write(Path(__file__).resolve().parent.parent / 'docs' / 'import-contract-v2.md', 'timestamp-extension.md')
        return Response(content.getvalue(), media_type='application/zip',
                        headers={'Content-Disposition': f'attachment; filename="{name}"'})

    @app.post('/api/workspaces/{scope}/versions', response_model=VersionView, status_code=201,
              responses={413: {'description': 'Logical upload exceeds 10,000,000 bytes'}})
    def create_version(scope: Scope, body: UploadManifest, request: Request):
        size = sum(f.size for f in body.files)
        with database.write() as session:
            user = authorize(request, session, scope, 'import')
            if size > MAX_BYTES:
                raise HTTPException(413, 'upload_too_large')
            if len({f.name for f in body.files}) != len(body.files):
                raise HTTPException(422, 'duplicate_filename')
            settings.data_dir.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(settings.data_dir).free < settings.import_reserve_bytes + size:
                raise HTTPException(503, 'storage_full')
            version = DataVersion(id=str(uuid4()), scope=scope, uploader_id=user.id, status='receiving',
                                  contract_version=body.contract_version, created_at=int(time.time()))
            session.add(version)
            session.flush()
            for entry in body.files:
                session.add(Attachment(id=str(uuid4()), version_id=version.id, scope=scope,
                    name=entry.name, kind=entry.kind, expected_size=entry.size, received_size=0,
                    complete=False, receiving=False))
            session.flush()
            # Preserve manifest order independently of UUID sorting in later detail reads.
            result = version_view(session, version)
            by_name = {f.name: f for f in result.files}
            result.files = [by_name[f.name] for f in body.files]
            return result

    @app.put('/api/workspaces/{scope}/versions/{version_id}/files/{file_id}', response_model=FileView,
             responses={413: {'description': 'Received content exceeds declared size or logical limit'}})
    async def receive(scope: Scope, version_id: str, file_id: str, request: Request):
        with database.write() as session:
            user = authorize(request, session, scope, 'import')
            version = get_version(session, scope, version_id)
            f = get_file(session, version, file_id)
            if version.uploader_id != user.id:
                raise HTTPException(403, 'action_forbidden')
            if version.status != 'receiving' or f.complete or f.receiving or f.received_size:
                raise HTTPException(409, 'upload_state')
            f.receiving = True
            expected = f.expected_size
        final_path = attachment_path(settings, scope, version_id, file_id)
        path = final_path.with_suffix('.part')
        count, digest, failure = 0, hashlib.sha256(), None
        stream = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = path.open('xb')
            async for chunk in request.stream():
                if count + len(chunk) > expected:
                    failure = 'UPLOAD_SIZE'
                    break
                if shutil.disk_usage(path.parent).free < settings.import_reserve_bytes + len(chunk):
                    failure = 'STORAGE_FULL'
                    break
                await run_in_threadpool(stream.write, chunk)
                count += len(chunk)
                digest.update(chunk)
            if failure is None and count != expected:
                failure = 'RECEIVE_INTERRUPTED'
            await run_in_threadpool(stream.flush)
            await run_in_threadpool(os.fsync, stream.fileno())
        except (ClientDisconnect, OSError):
            failure = 'RECEIVE_INTERRUPTED'
        except BaseException:
            failure = 'RECEIVE_INTERRUPTED'
            raise
        finally:
            try:
                if stream:
                    stream.close()
            except OSError:
                failure = 'STORAGE_FULL'
            if path.is_file():
                try:
                    os.replace(path, final_path)
                    path = final_path
                except OSError:
                    failure = 'RECEIVE_INTERRUPTED'
            checksum = digest.hexdigest()
            if failure and path.is_file():
                # A failed write can have persisted fewer bytes than requested. Report the actual extent.
                count = path.stat().st_size
                try:
                    with path.open('rb') as saved:
                        checksum = hashlib.file_digest(saved, 'sha256').hexdigest()
                except OSError:
                    checksum = None
            with anyio.CancelScope(shield=True):
                with database.write() as session:
                    version = get_version(session, scope, version_id)
                    f = get_file(session, version, file_id)
                    f.received_size, f.sha256, f.receiving = count, checksum, False
                    f.complete = failure is None
                    if failure:
                        version.status, version.failure_code = 'interrupted', failure
                    session.flush()
                    result = FileView(**{k: getattr(f, k) for k in FileView.model_fields})
        if failure:
            raise HTTPException(413 if failure == 'UPLOAD_SIZE' else 503,
                                'upload_too_large' if failure == 'UPLOAD_SIZE' else 'receive_interrupted')
        return result

    @app.post('/api/workspaces/{scope}/versions/{version_id}/complete', response_model=VersionView, status_code=202)
    def complete(scope: Scope, version_id: str, request: Request):
        with database.write() as session:
            user = authorize(request, session, scope, 'import')
            version = get_version(session, scope, version_id)
            if version.uploader_id != user.id:
                raise HTTPException(403, 'action_forbidden')
            if version.status != 'receiving':
                raise HTTPException(409, 'upload_state')
            files = session.scalars(select(Attachment).where(Attachment.version_id == version.id)).all()
            if any(not f.complete or f.receiving for f in files):
                raise HTTPException(409, 'upload_incomplete')
            version.status, version.received_at = 'queued', int(time.time())
            session.flush()
            return version_view(session, version)

    @app.get('/api/workspaces/{scope}/versions', response_model=VersionPage)
    def versions(scope: Scope, request: Request, offset: int = 0):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            if offset < 0:
                raise HTTPException(422, 'invalid_request')
            query = select(DataVersion).where(DataVersion.scope == scope)
            total = session.scalar(select(func.count()).select_from(query.subquery()))
            rows = session.scalars(query.order_by(DataVersion.created_at.desc(), DataVersion.id).offset(offset).limit(20))
            return VersionPage(total=total, versions=[version_view(session, v) for v in rows])

    @app.get('/api/workspaces/{scope}/versions/{version_id}', response_model=VersionView)
    def detail(scope: Scope, version_id: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            return version_view(session, get_version(session, scope, version_id))

    @app.get('/api/workspaces/{scope}/versions/{version_id}/records/{group}', response_model=RecordPage)
    def records(scope: Scope, version_id: str, group: str, request: Request, offset: int = 0):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            version = get_version(session, scope, version_id)
            if group not in FIELDS or offset < 0:
                raise HTTPException(422, 'invalid_request')
            if version.status != 'ready':
                raise HTTPException(409, 'version_not_ready')
            query = select(InputRecord).where(InputRecord.version_id == version.id, InputRecord.group == group)
            total = session.scalar(select(func.count()).select_from(query.subquery()))
            rows = session.scalars(query.order_by(InputRecord.ordinal).offset(offset).limit(100))
            return RecordPage(total=total, records=[{'values': r.values, 'location': r.location} for r in rows])

    @app.get('/api/workspaces/{scope}/versions/{version_id}/files/{file_id}', response_class=FileResponse)
    def download(scope: Scope, version_id: str, file_id: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            version = get_version(session, scope, version_id)
            f = get_file(session, version, file_id)
            path = received_path(settings, scope, version.id, f.id)
            if f.receiving or not path.is_file():
                raise HTTPException(409, 'file_not_available')
            return FileResponse(path, filename=f.name if f.complete else f.name + '.partial',
                                media_type='application/octet-stream', headers={'Cache-Control': 'no-store'})

    @app.post('/api/workspaces/{scope}/versions/{version_id}/context-checks', response_model=ContextReportView, status_code=201)
    def context_check(scope: Scope, version_id: str, body: EvaluationContext, request: Request):
        from .evaluation_inputs import check_context, INPUT_CONTEXT_VERSION
        with Session(database.engine) as session:
            authorize(request, session, scope, 'analyze')
            version = get_version(session, scope, version_id)
            if version.status != 'ready':
                raise HTTPException(409, 'version_not_ready')
            groups = {g: [] for g in FIELDS}
            for r in session.scalars(select(InputRecord).where(InputRecord.version_id == version.id).order_by(InputRecord.ordinal)):
                groups[r.group].append({'values': r.values, 'location': r.location})
            known = {r['values']['sku'] for r in groups['products']}
            if (len(set(body.skus)) != len(body.skus) or not set(body.skus) <= known or
                    set(body.history_sources) != set(body.skus) or not set(body.assumptions) <= set(body.skus)):
                raise HTTPException(422, 'invalid_request')
            report = session.scalar(select(ValidationReport).where(ValidationReport.version_id == version.id,
                                                                 ValidationReport.kind == 'static'))
            static_issues = report.issues
            contract_version = version.contract_version
        context = body.model_dump(mode='json') | {'contract_version': contract_version, 'rule_version': INPUT_CONTEXT_VERSION}
        problems = check_context(groups, context, static_issues)
        with database.write() as session:
            authorize(request, session, scope, 'analyze')
            report = ValidationReport(id=str(uuid4()), version_id=version_id, scope=scope, kind='context',
                                      created_at=int(time.time()), context=context, issues=problems)
            session.add(report)
            return ContextReportView(id=report.id, version_id=version_id, context=context,
                                     created_at=report.created_at, issues=problems)

    @app.get('/api/workspaces/{scope}/versions/{version_id}/context-checks', response_model=list[ContextReportView])
    def context_reports(scope: Scope, version_id: str, request: Request):
        with Session(database.engine) as session:
            authorize(request, session, scope)
            get_version(session, scope, version_id)
            return [ContextReportView(id=r.id, version_id=version_id, context=r.context, created_at=r.created_at,
                                      issues=r.issues) for r in session.scalars(select(ValidationReport).where(
                ValidationReport.version_id == version_id, ValidationReport.kind == 'context').order_by(
                    ValidationReport.created_at, ValidationReport.id))]
