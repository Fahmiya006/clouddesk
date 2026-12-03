"""Alembic migration environment.

Connects to the database using our app Settings and compares the models
(Base.metadata) against the database when you run "alembic revision --autogenerate".
"""

from logging.config import fileConfig

from alembic import context

from app.core.config import get_settings
from app.core.database import Base
from app.core.database import engine as app_engine

# Import every module's models here so Alembic can see their tables, e.g.:
# from app.modules.monitors import models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Generate SQL without connecting ("alembic upgrade head --sql")."""
    url = get_settings().database_url.render_as_string(hide_password=False)
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and apply migrations."""
    with app_engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
