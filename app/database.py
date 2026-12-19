"""
Database connection and session management for Spotify MusiVault.
"""

import os
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base


class DatabaseManager:
    """Manages database connections and sessions."""

    def __init__(self, database_url=None):
        if database_url is None:
            # Default to SQLite database in the project root
            db_path = os.getenv("MUSIVAULT_DATABASE_PATH") or os.path.join(
                os.path.dirname(os.path.dirname(__file__)), "spotify_data.db"
            )
            db_path = os.path.abspath(os.path.expanduser(db_path))
            database_url = f"sqlite:///{db_path}"

        self.engine = create_engine(database_url, echo=False)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def create_tables(self):
        """Create all database tables."""
        path = self.engine.url.database
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version > 1:
                    raise RuntimeError("This database requires a newer MusiVault version.")
                existing = connection.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type='table'"
                ).fetchone()[0]
                if version < 1 and existing:
                    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
                    with closing(sqlite3.connect(f"{path}.pre-migration-{stamp}.bak")) as backup:
                        connection.backup(backup)
        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as connection:
            # Version 1 is additive: older collectors may lack newer metadata columns.
            for table in Base.metadata.sorted_tables:
                known = {
                    row[1]
                    for row in connection.exec_driver_sql(f'PRAGMA table_info("{table.name}")')
                }
                for column in table.columns:
                    if column.name not in known:
                        if column.primary_key:
                            raise RuntimeError(
                                f"Cannot migrate missing primary key in {table.name}."
                            )
                        sql_type = column.type.compile(dialect=self.engine.dialect)
                        connection.exec_driver_sql(
                            f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {sql_type}'
                        )
            connection.exec_driver_sql("PRAGMA user_version=1")

    def drop_tables(self):
        """Drop all database tables."""
        Base.metadata.drop_all(bind=self.engine)

    def get_session(self):
        """Get a new database session."""
        return self.SessionLocal()

    @contextmanager
    def session_scope(self):
        """Provide a transactional scope around a series of operations."""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


# Global database manager instance
db_manager = None
_context_manager = ContextVar("database_manager", default=None)


def manager():
    global db_manager
    active = _context_manager.get()
    if active is not None:
        return active
    if db_manager is None:
        from app.settings import settings

        path = settings()["MUSIVAULT_DATABASE_PATH"]
        db_manager = DatabaseManager(f"sqlite:///{path}")
    return db_manager


@contextmanager
def use_database(database):
    token = _context_manager.set(database)
    try:
        yield database
    finally:
        _context_manager.reset(token)


def get_database_path() -> str:
    """Return the configured SQLite database path."""

    url = manager().engine.url
    if url.get_backend_name() != "sqlite" or not url.database:
        raise RuntimeError("Backup commands currently require a file-backed SQLite database.")
    return os.path.abspath(url.database)


def init_database():
    """Initialize the database by creating all tables."""
    manager().create_tables()
    print("Database initialized successfully!")


def get_db_session():
    """Get a database session."""
    return manager().get_session()


@contextmanager
def db_session():
    """Context manager for database sessions."""
    with manager().session_scope() as session:
        yield session
