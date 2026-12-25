import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app.dependencies import CurrentUser, get_current_user
from app.main import app


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.fixture
def created_user(client: TestClient) -> dict[str, int | str]:
    response = client.post(
        "/users/",
        json={
            "username": "ang",
            "email": "ang@example.com",
        },
    )

    assert response.status_code == 201
    data = response.json()

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("id"), int)
        or not isinstance(data.get("username"), str)
        or not isinstance(data.get("email"), str)
    ):
        raise AssertionError("Invalid user response")

    return data


def test_create_user(client: TestClient) -> None:
    response = client.post(
        "/users/",
        json={
            "username": "test_create",
            "email": "test_create@example.com",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "username": "test_create",
        "email": "test_create@example.com",
    }


def test_create_user_with_exists_username(
    client: TestClient, created_user: dict[str, int | str]
) -> None:
    response = client.post(
        "/users/",
        json={
            "username": created_user["username"],
            "email": f"another_{created_user['email']}",
        },
    )

    assert response.status_code == 409
    assert response.json()["message"] == "Username already exists"


def test_create_user_with_exists_email(
    client: TestClient, created_user: dict[str, int | str]
) -> None:
    response = client.post(
        "/users/",
        json={
            "username": f"{created_user['username']}_another",
            "email": created_user["email"],
        },
    )

    assert response.status_code == 409
    assert response.json()["message"] == "Email already exists"


def test_get_user_cache_miss(
    client: TestClient,
    created_user: dict[str, int | str],
    redis_mock: MagicMock,
) -> None:
    user_id = created_user["id"]

    redis_mock.get.return_value = None

    response = client.get(f"/users/{user_id}")

    assert response.status_code == 200
    assert response.json() == created_user

    redis_mock.get.assert_called_once_with(f"user:{user_id}")
    redis_mock.set.assert_called_once()


def test_get_user_not_found(
    client: TestClient,
    redis_mock: MagicMock,
) -> None:
    response = client.get("/users/-1")

    assert response.status_code == 404

    redis_mock.get.assert_called_once_with("user:-1")
    redis_mock.set.assert_called_once_with(
        "user:-1",
        "__NOT_FOUND__",
        ex=60,
        nx=True,
    )


def test_chat_success(client: TestClient) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "model": "qwen",
            "temperature": 0.7,
        },
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "You said: Hello"


def test_chat_invalid_temperature(client: TestClient) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "model": "qwen",
            "temperature": 3,
        },
    )

    assert response.json()["message"] == "Request validation failed"
    assert response.json()["code"] == 422


def test_get_profile(client: TestClient) -> None:
    response = client.get("/profile")

    assert response.status_code == 200
    assert response.json() == {"user": {"id": 1, "name": "Alice", "role": "admin"}}


def test_get_admin(client: TestClient) -> None:
    response = client.get("/admin")

    assert response.status_code == 200
    assert response.json() == {"user": {"id": 1, "name": "Alice", "role": "admin"}}


def override_get_normal_user() -> CurrentUser:
    return {
        "id": 2,
        "name": "Bob",
        "role": "user",
    }


def test_admin_access_forbidden(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_user,
        override_get_normal_user,
    )

    response = client.get("/admin")

    assert response.status_code == 403
    assert response.json() == {
        "code": 403,
        "message": "Admin permission required",
        "path": "/admin",
    }


def test_get_user_cache_hit(
    client: TestClient,
    redis_mock: MagicMock,
) -> None:
    cached_user = {
        "id": 100,
        "username": "Rainys",
        "email": "rainys@example.com",
    }

    redis_mock.get.return_value = json.dumps(cached_user)

    with patch("app.services.user.user_repository.get_user_by_id") as mock_get_user:
        response = client.get("/users/100")
        mock_get_user.assert_not_called()

    assert response.status_code == 200
    assert response.json() == cached_user

    redis_mock.get.assert_called_once_with("user:100")
    redis_mock.set.assert_not_called()


def test_get_user_cache_read_error(
    client: TestClient,
    created_user: dict[str, int | str],
    redis_mock: MagicMock,
) -> None:
    user_id = created_user["id"]

    redis_mock.get.side_effect = RedisError("Redis unavailable")

    response = client.get(f"/users/{user_id}")

    assert response.status_code == 200
    assert response.json() == created_user

    redis_mock.get.assert_called_once_with(f"user:{user_id}")
    redis_mock.set.assert_called_once()


def test_get_user_cache_write_error(
    client: TestClient,
    created_user: dict[str, int | str],
    redis_mock: MagicMock,
) -> None:
    user_id = created_user["id"]

    redis_mock.set.side_effect = RedisError("Redis write failed")

    response = client.get(f"/users/{user_id}")

    assert response.status_code == 200
    assert response.json() == created_user

    redis_mock.get.assert_called_once_with(f"user:{user_id}")
    redis_mock.set.assert_called_once()


def test_get_user_invalid_cache(
    client: TestClient,
    created_user: dict[str, int | str],
    redis_mock: MagicMock,
) -> None:
    user_id = created_user["id"]

    redis_mock.get.return_value = "invalid_json"

    response = client.get(f"/users/{user_id}")

    assert response.status_code == 200
    assert response.json() == created_user

    redis_mock.get.assert_called_once_with(f"user:{user_id}")
    redis_mock.set.assert_called_once()


def test_get_user_negative_cache_hit(
    client: TestClient,
    redis_mock: MagicMock,
) -> None:
    redis_mock.get.return_value = "__NOT_FOUND__"

    with patch("app.services.user.user_repository.get_user_by_id") as mock_get_user:
        response = client.get("/users/999999")

        mock_get_user.assert_not_called()

    assert response.status_code == 404

    redis_mock.get.assert_called_once_with("user:999999")
    redis_mock.set.assert_not_called()
