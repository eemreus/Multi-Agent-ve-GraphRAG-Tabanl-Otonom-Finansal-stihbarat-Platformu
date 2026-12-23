"""Alembic ortamı. Bağlantı: DATABASE_URL (örn. postgresql+psycopg://kullanıcı:parola@localhost:5432/paragoz)."""
import os

from alembic import context
from sqlalchemy import create_engine

from db.modeller import Base
from src.ortam import env_yukle

target_metadata = Base.metadata


def _url() -> str:
    env_yukle()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL tanımlı değil. .env.example dosyasındaki örneğe bakın.")
    return url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
