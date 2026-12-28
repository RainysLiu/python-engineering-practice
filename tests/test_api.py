import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)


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

    data = response.json()

    assert type(data["id"]) is int
    assert data["id"] > 0

    assert data == {
        "id": data["id"],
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


def test_chat_success(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": 0.7,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "answer": "Mock LLM response",
        "model": "qwen4-max",
        "usage": 100,
    }

    llm_mock.chat.assert_called_once_with(
        message="Hello",
        temperature=0.7,
    )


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


def test_chat_default_temperature(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat",
        json={"message": "Hello"},
    )

    assert response.status_code == 200

    llm_mock.chat.assert_called_once_with(
        message="Hello",
        temperature=None,
    )


def test_chat_zero_temperature(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": 0.0,
        },
    )

    assert response.status_code == 200

    llm_mock.chat.assert_called_once_with(
        message="Hello",
        temperature=0.0,
    )


@pytest.mark.parametrize("temperature", [-0.1, 2.0, 3.0])
def test_chat_invalid_temperature(
    client: TestClient,
    llm_mock: MagicMock,
    temperature: float,
) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": temperature,
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == 422

    llm_mock.chat.assert_not_called()


class UnknownLLMError(LLMError):
    pass


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_message"),
    [
        pytest.param(
            LLMTimeoutError("Mock upstream timeout"),
            504,
            "LLM request timed out",
            id="timeout",
        ),
        pytest.param(
            LLMConnectionError("Mock connection error"),
            503,
            "LLM service unavailable",
            id="connection",
        ),
        pytest.param(
            LLMRateLimitError("Mock rate limit"),
            503,
            "LLM service temporarily busy",
            id="rate_limit",
        ),
        pytest.param(
            LLMAuthenticationError("Mock auth error"),
            500,
            "LLM service configuration error",
            id="auth",
        ),
        pytest.param(
            LLMResponseError("Mock response error"),
            502,
            "Invalid response from LLM service",
            id="response",
        ),
        pytest.param(
            LLMError("Mock error"), 502, "LLM provider request failed", id="generic"
        ),
        pytest.param(
            UnknownLLMError("Mock unknown error"),
            502,
            "LLM provider request failed",
            id="unknown",
        ),
    ],
)
def test_chat_timeout(
    client: TestClient,
    llm_mock: MagicMock,
    error: LLMError,
    expected_status: int,
    expected_message: str,
) -> None:
    llm_mock.chat.side_effect = error

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == expected_status
    assert response.json() == {
        "code": expected_status,
        "message": expected_message,
        "path": "/chat",
    }
    llm_mock.chat.assert_called_once_with(message="Hello", temperature=None)
