import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.dependencies import get_current_user_id
from app.main import app
from app.models.conversation import Conversation
from app.models.user import User
from app.repositories import conversation as conversation_repository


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
def authenticated_client(
    client: TestClient,
    current_user: User,
) -> TestClient:
    app.dependency_overrides[get_current_user_id] = lambda: current_user.id

    return client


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


def test_create_conversation(
    authenticated_client: TestClient,
    current_user: User,
) -> None:
    response = authenticated_client.post(
        "/conversations/",
        json={"title": "  Python Learning  "},
    )

    assert response.status_code == 201

    body = response.json()

    assert body["id"] > 0
    assert body["title"] == "Python Learning"
    assert body["user_id"] == current_user.id
    assert body["created_at"] is not None
    assert body["updated_at"] is not None


@pytest.mark.parametrize(
    "title",
    [
        "   ",
        "a" * 201,
    ],
)
def test_create_conversation_invalid_title(
    authenticated_client: TestClient,
    title: str,
) -> None:
    response = authenticated_client.post(
        "/conversations/",
        json={"title": title},
    )

    assert response.status_code == 422
    assert response.json()["code"] == 422


def test_get_conversation(
    authenticated_client: TestClient,
    conversation: Conversation,
) -> None:
    response = authenticated_client.get(
        f"/conversations/{conversation.id}",
    )

    assert response.status_code == 200

    body = response.json()

    assert body["id"] == conversation.id
    assert body["title"] == conversation.title
    assert body["user_id"] == conversation.user_id


def test_get_conversation_not_found(
    authenticated_client: TestClient,
) -> None:
    response = authenticated_client.get(
        "/conversations/-1",
    )

    assert response.status_code == 404

    body = response.json()

    assert body["code"] == 404
    assert body["message"] == "Conversation -1 not found"
    assert body["path"] == "/conversations/-1"


def test_list_conversations(
    authenticated_client: TestClient,
    conversation: Conversation,
    other_conversation: Conversation,
) -> None:
    response = authenticated_client.get(
        "/conversations/",
    )

    assert response.status_code == 200

    body = response.json()

    ids = [item["id"] for item in body]

    assert conversation.id in ids
    assert other_conversation.id not in ids
    assert len(body) == 1


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"limit": 0},
        {"limit": 101},
    ],
)
def test_list_conversations_invalid_pagination(
    authenticated_client: TestClient,
    params: dict[str, int],
) -> None:
    response = authenticated_client.get(
        "/conversations/",
        params=params,
    )

    assert response.status_code == 422


def test_list_empty_messages(
    authenticated_client: TestClient,
    conversation: Conversation,
) -> None:
    response = authenticated_client.get(
        f"/conversations/{conversation.id}/messages",
    )

    assert response.status_code == 200
    assert response.json() == []


def test_delete_conversation(
    authenticated_client: TestClient,
    conversation: Conversation,
) -> None:
    conversation_id = conversation.id

    response = authenticated_client.delete(
        f"/conversations/{conversation_id}",
    )

    assert response.status_code == 204
    assert response.content == b""

    response = authenticated_client.get(
        f"/conversations/{conversation_id}",
    )

    assert response.status_code == 404


def test_get_other_user_conversation(
    authenticated_client: TestClient,
    other_conversation: Conversation,
) -> None:
    response = authenticated_client.get(
        f"/conversations/{other_conversation.id}",
    )

    assert response.status_code == 404


def test_delete_other_user_conversation(
    authenticated_client: TestClient,
    other_conversation: Conversation,
    db_session: Session,
) -> None:
    conversation_id = other_conversation.id

    db_session.commit()

    response = authenticated_client.delete(
        f"/conversations/{conversation_id}",
    )

    assert response.status_code == 404

    db_session.expire_all()

    result = db_session.get(
        Conversation,
        conversation_id,
    )

    assert result is not None


def test_list_other_user_messages(
    authenticated_client: TestClient,
    other_conversation: Conversation,
) -> None:
    response = authenticated_client.get(
        f"/conversations/{other_conversation.id}/messages",
    )

    assert response.status_code == 404
