from alembic import context

from selection_agent.models import Base

engine = context.config.attributes["engine"]
with engine.connect() as connection:
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    context.configure(connection=connection, target_metadata=Base.metadata)
    context.run_migrations()
    connection.commit()
