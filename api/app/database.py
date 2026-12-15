"""Use the database explicitly assigned to this fixed profile runtime."""
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.profiles import PROFILE_KEY


def database_url():
    url = make_url(os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://sponsor_app:local_demo_only@localhost:5435/sponsor_intelligence",
    ))
    expected = "sponsor_intelligence" if PROFILE_KEY == "cardiovascular" else f"sponsor_intelligence_{PROFILE_KEY}"
    if url.database != expected:
        raise ValueError(f"Database name does not match CRO_PROFILE={PROFILE_KEY}")
    return url


def prepare_database():
    url = database_url()
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                name = connection.dialect.identifier_preparer.quote(url.database)
                connection.exec_driver_sql(f"CREATE DATABASE {name}")
    finally:
        admin.dispose()


if __name__ == "__main__":
    prepare_database()
