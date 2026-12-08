"""Alembic environment: DATABASE_URL from the app settings, unless a URL is given with `-x url=...` or set on the
config (tests)."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from api.db import sqlalchemy_url
from api.models import Base
from api.settings import get_settings

config = context.config
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

url = (
    context.get_x_argument(as_dictionary=True).get("url")
    or config.get_main_option("sqlalchemy.url")
    or sqlalchemy_url(get_settings().database_url)
)


def run() -> None:
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
