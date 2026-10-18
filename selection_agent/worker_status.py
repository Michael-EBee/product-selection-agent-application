"""A bounded service heartbeat; only the OS-lock owner starts this monitor."""
import time
from contextlib import contextmanager
from threading import Event, Thread
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy.exc import OperationalError

from .db import Database
from .models import WorkerHeartbeat

HEARTBEAT_INTERVAL=1
STALE_SECONDS=10


class WorkerView(BaseModel):
    state: Literal['never_started','available','unavailable','stopped']
    available: bool
    instance_id: str | None
    started_at: float | None
    heartbeat_at: float | None
    stopped_at: float | None
    stale_after_seconds: int = STALE_SECONDS


def worker_view(session):
    row=session.get(WorkerHeartbeat,1)
    if row is None:
        return WorkerView(state='never_started',available=False,instance_id=None,started_at=None,heartbeat_at=None,stopped_at=None)
    available=row.stopped_at is None and 0<=time.time()-row.heartbeat_at<=STALE_SECONDS
    return WorkerView(state='stopped' if row.stopped_at is not None else 'available' if available else 'unavailable',
        available=available,**{k:getattr(row,k) for k in ('instance_id','started_at','heartbeat_at','stopped_at')})


@contextmanager
def monitor(settings):
    database=Database(settings)
    stopped=Event()
    instance=str(uuid4())
    with database.write() as session:
        row=session.get(WorkerHeartbeat,1)
        if row is None:
            row=WorkerHeartbeat(id=1)
            session.add(row)
        row.instance_id=instance
        row.started_at=row.heartbeat_at=time.time()
        row.stopped_at=None

    def pulse():
        while not stopped.wait(HEARTBEAT_INTERVAL):
            try:
                with database.write() as session:
                    row=session.get(WorkerHeartbeat,1)
                    if row.instance_id!=instance:
                        return
                    row.heartbeat_at=time.time()
            except OperationalError:
                # A failed update must eventually read unavailable, never fabricate a pulse.
                pass
    thread=Thread(target=pulse,name='selection-worker-heartbeat',daemon=True)
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join(timeout=3)
        with database.write() as session:
            row=session.get(WorkerHeartbeat,1)
            if row.instance_id==instance:
                row.stopped_at=time.time()
        database.engine.dispose()
