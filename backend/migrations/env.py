import os

from alembic import context
from sqlalchemy import create_engine, text

url = os.environ["MIGRACION_DATABASE_URL"]


def run_migrations_online() -> None:
    engine = create_engine(url)
    with engine.connect() as conn:
        # La tabla de versiones de Alembic vive en el schema del chatbot.
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS chatbot"))
        conn.commit()
        context.configure(connection=conn, version_table_schema="chatbot")
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
