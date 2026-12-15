from alembic import context
from db import engine


def migrate(connection):
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is None:
    with engine().connect() as conn:
        migrate(conn)
else:
    migrate(connection)
