import os
from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import Base, get_db
from app.dependencies import get_redis
from app.llm.client import LLMClient
from app.llm.schemas import LLMResponse
from app.main import app

load_dotenv()

TEST_DATABASE_NAME = os.getenv("TEST_DATABASE_NAME")
TEST_DATABASE_PASSWORD = os.getenv("POSTGRES_PASSWORD")

if not TEST_DATABASE_NAME:
    raise RuntimeError("TEST_DATABASE_NAME is not configured")

if TEST_DATABASE_NAME != "python_engineering_test":
    raise RuntimeError(f"Refusing to run tests against database: {TEST_DATABASE_NAME}")

if not TEST_DATABASE_PASSWORD:
    raise RuntimeError("POSTGRES_PASSWORD is not configured")

TEST_DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username="app_user",
    password=TEST_DATABASE_PASSWORD,
    host="localhost",
    port=5432,
    database=TEST_DATABASE_NAME,
)

test_engine = create_engine(
    TEST_DATABASE_URL,
    pool_pre_ping=True,
)


@pytest.fixture(scope="session")
def setup_test_database() -> Generator[None, None, None]:
    Base.metadata.create_all(bind=test_engine)

    try:
        yield
    finally:
        try:
            Base.metadata.drop_all(bind=test_engine)
        finally:
            test_engine.dispose()


@pytest.fixture
def db_session(
    setup_test_database: None,
) -> Generator[Session, None, None]:
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )

    try:
        yield session
    finally:
        try:
            session.close()
        finally:
            try:
                transaction.rollback()
            finally:
                connection.close()


@pytest.fixture
def redis_mock() -> MagicMock:
    mock = MagicMock(spec=Redis)

    mock.get.return_value = None
    mock.set.return_value = True
    mock.delete.return_value = 1
    mock.ping.return_value = True

    return mock


@pytest.fixture
def llm_mock() -> MagicMock:
    mock = MagicMock(spec=LLMClient)

    mock.chat.return_value = LLMResponse(
        content="Mock LLM response",
        model="qwen4-max",
        total_tokens=100,
    )

    return mock


@pytest.fixture
def client(
    db_session: Session,
    redis_mock: MagicMock,
    llm_mock: MagicMock,
) -> Generator[TestClient, None, None]:
    original_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_redis() -> Redis:
        return redis_mock

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    try:
        with (
            patch("app.main.get_settings", return_value=MagicMock(spec=Settings)),
            patch("app.main.LLMClient", return_value=llm_mock),
            TestClient(app) as test_client,
        ):
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
