import os
from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.database import Base, get_db
from app.dependencies import get_redis, get_session_factory
from app.llm.client import LLMClient
from app.llm.schemas import LLMResponse
from app.main import app
from app.models.conversation import Conversation
from app.models.user import User
from app.repositories import conversation as conversation_repository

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
def db_connection(
    setup_test_database: None,
) -> Generator[Connection, None, None]:
    connection = test_engine.connect()
    transaction = connection.begin()

    try:
        yield connection
    finally:
        try:
            transaction.rollback()
        finally:
            connection.close()


@pytest.fixture
def db_session(
    db_connection: Connection,
) -> Generator[Session, None, None]:
    with Session(
        bind=db_connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    ) as session:
        yield session


@pytest.fixture
def db_session_factory(
    db_connection: Connection,
) -> sessionmaker[Session]:
    return sessionmaker(
        bind=db_connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )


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
    db_session_factory: sessionmaker[Session],
    redis_mock: MagicMock,
    llm_mock: MagicMock,
) -> Generator[TestClient, None, None]:
    original_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_session_factory() -> sessionmaker[Session]:
        return db_session_factory

    def override_get_redis() -> Redis:
        return redis_mock

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = override_get_session_factory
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


@pytest.fixture
def current_user(db_session: Session) -> User:
    user = User(
        username="conversation_user",
        email="conversation_user@example.com",
    )

    db_session.add(user)
    db_session.flush()

    return user


@pytest.fixture
def other_user(db_session: Session) -> User:
    user = User(
        username="other_conversation_user",
        email="other_conversation_user@example.com",
    )

    db_session.add(user)
    db_session.flush()

    return user


@pytest.fixture
def conversation(
    db_session: Session,
    current_user: User,
) -> Conversation:
    return conversation_repository.create_conversation(
        db=db_session,
        user_id=current_user.id,
        title="Test Conversation",
    )


@pytest.fixture
def other_conversation(
    db_session: Session,
    other_user: User,
) -> Conversation:
    return conversation_repository.create_conversation(
        db=db_session,
        user_id=other_user.id,
        title="Private Conversation",
    )
