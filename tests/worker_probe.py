"""Fault harness at a real SQLite boundary, only invoked by process acceptance tests."""
import sys
import time
from pathlib import Path
from threading import current_thread

from sqlalchemy import event
from sqlalchemy.engine import Engine

from selection_agent.config import Settings
from selection_agent.worker import serve

marker=Path(sys.argv[1])
mode=sys.argv[2] if len(sys.argv)>2 else 'analysis'
first_batch=False
paused=False


@event.listens_for(Engine,'before_cursor_execute')
def gate(connection,cursor,statement,parameters,context,many):
    global first_batch,paused
    if current_thread().name!='MainThread':
        return
    if statement.startswith('INSERT INTO analysis_batches') and parameters[1]==1:
        first_batch=True
    if mode=='validation' and statement.startswith('UPDATE data_versions') and 'validating' in parameters:
        first_batch=True
    if first_batch and not paused and statement=='BEGIN IMMEDIATE':
        paused=True
        marker.write_text('SIMULATED process barrier after the first batch commit',encoding='utf-8')
        deadline=time.monotonic()+60
        while not marker.with_suffix('.release').exists():
            if time.monotonic()>deadline:
                raise RuntimeError('SIMULATED barrier timed out')
            time.sleep(0.025)


serve(Settings.from_env())
