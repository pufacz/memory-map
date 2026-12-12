import os
from pathlib import Path

from alembic import command
from alembic.config import Config

HERE = Path(__file__).resolve().parent


def data_path():
    return Path(os.getenv("MEMORY_DATA", HERE.parent / "data")).resolve()


def database_url(folder=None):
    directory = folder or data_path()
    directory.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(directory / 'memories.db').as_posix()}"


def migrate(url):
    config = Config(str(HERE / "alembic.ini"))
    config.attributes["url"] = url
    command.upgrade(config, "head")
