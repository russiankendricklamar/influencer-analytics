import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from influencer_analytics.config import Settings
from influencer_analytics.db.models import Base


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    return Settings(db_name="influencer_analytics_test")


@pytest.fixture(scope="session")
def test_engine(test_settings: Settings) -> Engine:
    engine = create_engine(test_settings.database_url)
    Base.metadata.create_all(engine)
    yield engine  # type: ignore[misc]
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def db_session(test_engine: Engine) -> Session:
    session = sessionmaker(bind=test_engine)()
    yield session  # type: ignore[misc]
    session.rollback()
    session.close()
