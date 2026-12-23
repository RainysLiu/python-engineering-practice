import pytest
from fastapi.testclient import TestClient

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


def test_get_user(client: TestClient, created_user: dict[str, int | str]) -> None:
    user_id = created_user["id"]

    response = client.get(f"/users/{user_id}")

    assert response.status_code == 200
    assert response.json() == created_user


def test_get_user_not_found(client: TestClient) -> None:
    response = client.get("/users/-1")

    assert response.status_code == 404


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
