import psycopg2
from sqlalchemy import create_engine
from sqlalchemy.dialects import registry
from sqlalchemy.dialects.postgresql.psycopg2 import PGDialect_psycopg2
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from influencer_analytics.config import get_settings


class SupavisorDialect(PGDialect_psycopg2):
    """PgBouncer/Supavisor-safe dialect.

    Completely skips dialect initialization queries that hang on
    Supabase Supavisor in transaction pooling mode.
    """
    name = "postgresql"

    def initialize(self, connection):
        # Skip ALL init queries — provide safe defaults instead.
        # Supavisor hangs on: show standard_conforming_strings,
        # show default_transaction_isolation, etc.
        self.server_version_info = (17, 0)
        self.default_schema_name = "public"
        self.default_isolation_level = "READ COMMITTED"
        self._backslash_escapes = False
        self.supports_sane_multi_rowcount = True

    def get_default_isolation_level(self, dbapi_conn):
        return "READ COMMITTED"

    def get_isolation_level(self, dbapi_connection):
        return "READ COMMITTED"


registry.register("postgresql.supavisor", __name__, "SupavisorDialect")

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_raw_connection():
    """Return a raw psycopg2 connection (works through Supabase pooler)."""
    settings = get_settings()
    return psycopg2.connect(settings.database_url)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            "postgresql+supavisor://",
            creator=get_raw_connection,
            poolclass=NullPool,
            echo=False,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine())
    return _session_factory


def get_session() -> Session:
    factory = get_session_factory()
    return factory()
