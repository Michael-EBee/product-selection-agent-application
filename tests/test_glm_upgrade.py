"""Upgrade an actual 0007 database with linked failed/successful AI history."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config

from selection_agent.admin import create_user
from selection_agent.config import Settings
from selection_agent.db import Database,migrate
from selection_agent.samples import sample_data
from selection_agent.worker import run_once
from selection_agent.ai_worker import run_ai_once
from tests.test_ai import ask,ROOT
from tests.test_analysis import context,worker
from tests.test_decisions import login
from tests.test_imports import upload,csv_payload
from tests.test_session import PASSWORD


def table_fingerprints(path):
    with sqlite3.connect(path) as connection:
        names=[r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            if r[0] not in {'alembic_version','sqlite_sequence'}]
        return {name:hashlib.sha256(json.dumps(connection.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall(),
            ensure_ascii=False,sort_keys=True).encode()).hexdigest() for name in names}


def test_0007_upgrade_preserves_all_rows_and_self_referencing_retries(tmp_path):
    settings=Settings(data_dir=tmp_path)
    database=Database(settings)
    config=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    config.attributes['engine']=database.engine
    command.upgrade(config,'0007')
    create_user(database,'importer',PASSWORD,'selector',['test'])
    client=login(settings,'importer')
    vid=upload(client,csv_payload(sample_data()),scope='test');assert run_once(settings)
    job=client.post(f'{ROOT}/analyses',json={'version_id':vid,'context':context(),'request_key':'SIM-UPGRADE'}).json()
    worker(settings)
    failed=ask(client,job['id']).json()
    stub=replace(settings,ai_mode='stub');client=login(stub,'importer')
    retry=client.post(f"{ROOT}/ai/requests/{failed['id']}/retry",json={'request_key':'SIM-UPGRADE-RETRY','language':'en'}).json()
    assert run_ai_once(stub)
    completed=client.get(f"{ROOT}/ai/requests/{retry['id']}").json()
    assert completed['status']=='completed' and completed['retry_of_id']==failed['id']
    before=table_fingerprints(settings.database_path)
    database.engine.dispose()
    migrate(settings)
    assert table_fingerprints(settings.database_path)==before
    with sqlite3.connect(settings.database_path) as connection:
        assert connection.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert connection.execute('SELECT version_num FROM alembic_version').fetchone()==('0008',)
    client=login(replace(settings,ai_mode='glm'),'importer')
    new=ask(client,job['id'],'SIM-AFTER-UPGRADE').json()
    assert new['provider_kind']=='glm' and new['sequence']>completed['sequence']
    assert client.get(f"{ROOT}/ai/requests/{retry['id']}").json()==completed
