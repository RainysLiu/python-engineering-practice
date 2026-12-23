import os
from collections.abc import Generator

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.main import app

load_dotenv()

TEST_DATABASE_NAME = os.getenv("TEST_DATABASE_NAME")
TEST_DATABASE_PASSWORD = os.getenv("POSTGRES_PASSWORD")

if not TEST_DATABASE_NAME:
    raise RuntimeError("TEST_DATABASE_NAME is not configured")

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


@pytest.fixture(scope="session", autouse=True)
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
def db_session() -> Generator[Session, None, None]:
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
def client(db_session: Session) -> Generator[TestClient, None, None]:
    original_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
