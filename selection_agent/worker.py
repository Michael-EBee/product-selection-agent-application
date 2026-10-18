"""One supervised process handles imports and analyses. No model/network calls."""
import hashlib
import os
import time
from uuid import uuid4

from sqlalchemy import select

from .db import Database
from .models import DataVersion, Attachment, InputRecord, ValidationReport, AnalysisJob
from .imports import attachment_path
from .import_validation import parse_files, static_report, FileProblem, issue, input_fingerprint


def serve(settings, once=False):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    # OS lock is released on termination. A stale lock filename does not block recovery.
    with (settings.data_dir / 'worker.lock').open('a+b') as lock:
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise SystemExit('A worker is already running for this data directory') from None
        else:
            import fcntl
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise SystemExit('A worker is already running for this data directory') from None
        recover_validations(settings)
        from .worker_status import monitor
        with monitor(settings):
            while True:
                worked = run_once(settings)
                if not worked:
                    from .analyses import run_analysis_once
                    worked = run_analysis_once(settings)
                if once:
                    return
                if not worked:
                    time.sleep(0.5)


def recover_validations(settings):
    database = Database(settings)
    try:
        with database.write() as session:
            for version in session.scalars(select(DataVersion).where(DataVersion.status == 'validating')):
                version.status, version.failure_code = 'failed', 'VALIDATION_INTERRUPTED'
                version.finished_at = int(time.time())
            for job in session.scalars(select(AnalysisJob).where(AnalysisJob.status == 'running')):
                job.status, job.failure_code, job.finished_at = 'failed', 'ANALYSIS_INTERRUPTED', int(time.time())
    finally:
        database.engine.dispose()


def run_once(settings):
    database = Database(settings)
    try:
        with database.write() as session:
            version = session.scalar(select(DataVersion).where(DataVersion.status == 'queued').order_by(
                DataVersion.received_at, DataVersion.id).limit(1))
            if not version:
                return False
            version.status, version.started_at = 'validating', int(time.time())
            version_id, scope = version.id, version.scope
            contract_version = version.contract_version
            files = [{'name': f.name, 'kind': f.kind, 'sha256': f.sha256,
                      'path': attachment_path(settings, scope, version_id, f.id)}
                     for f in session.scalars(select(Attachment).where(Attachment.version_id == version_id))]
        groups, fingerprint = None, None
        try:
            for f in files:
                with f['path'].open('rb') as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != f['sha256']:
                        raise FileProblem('INTEGRITY', {'file': f['name']})
            groups = parse_files(files, contract_version)
            problems = static_report(groups, {f['name'] for f in files if f['kind'] == 'attachment'})
            fingerprint = input_fingerprint(groups)
            state, failure = ('invalid', None) if any(p['severity'] == 'file' for p in problems) else ('ready', None)
        except FileProblem as exc:
            p = issue(exc.code, severity='file')
            p['location'] = exc.location
            problems, state, failure = [p], 'invalid', None
        except Exception:
            # Preserve raw files and a stable code; never expose source content/tracebacks in responses.
            problems, state, failure = [issue('VALIDATION_FAILED', severity='file')], 'failed', 'VALIDATION_FAILED'
        with database.write() as session:
            version = session.get(DataVersion, version_id)
            session.add(ValidationReport(id=str(uuid4()), version_id=version_id, scope=scope,
                kind='static', created_at=int(time.time()), context={'fingerprint': fingerprint}, issues=problems))
            if state == 'ready':
                for group, rows in groups.items():
                    for ordinal, row in enumerate(rows):
                        session.add(InputRecord(id=str(uuid4()), version_id=version_id, scope=scope,
                            group=group, ordinal=ordinal, values=row['values'], location=row['location']))
            session.flush()
            version.status, version.failure_code, version.finished_at = state, failure, int(time.time())
        return True
    finally:
        database.engine.dispose()
