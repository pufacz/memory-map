from alembic import context
from database import database_url
from models import Memory
from sqlalchemy import create_engine

engine = create_engine(context.config.attributes.get("url") or database_url())
with engine.connect() as connection:
    context.configure(
        connection=connection, target_metadata=Memory.metadata, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
