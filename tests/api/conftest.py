import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user_id
from app.main import app
from app.models.user import User


@pytest.fixture
def authenticated_client(
    client: TestClient,
    current_user: User,
) -> TestClient:
    app.dependency_overrides[get_current_user_id] = lambda: current_user.id

    return client
