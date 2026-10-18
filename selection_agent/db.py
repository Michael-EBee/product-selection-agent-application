from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from .config import Settings


class Database:
    def __init__(self, settings: Settings):
        self.engine = create_engine(
            f"sqlite:///{settings.database_path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 2},
        )

        @event.listens_for(self.engine, "connect")
        def initialize_connection(connection, _):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if cursor.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
                raise RuntimeError("SQLite foreign key enforcement unavailable")
            cursor.close()

    @contextmanager
    def write(self):
        with Session(self.engine) as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            try:
                yield session
                session.commit()
            except BaseException:
                session.rollback()
                raise


def migrate(settings: Settings):
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    database = Database(settings)
    try:
        with database.engine.connect() as connection:
            if connection.exec_driver_sql("PRAGMA journal_mode").scalar_one() != "delete":
                raise RuntimeError("Task 01 requires SQLite rollback journal mode")
        config = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
        config.attributes["engine"] = database.engine
        command.upgrade(config, "head")
    finally:
        database.engine.dispose()
