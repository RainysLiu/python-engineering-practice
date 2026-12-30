from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.llm.exceptions import LLMError
from app.llm.schemas import LLMMessage
from app.models.conversation import Conversation
from app.repositories import message as message_repository
from tests.helpers.chat import (
    make_broken_chat_stream,
    make_chat_stream,
    parse_sse_events,
)


def test_conversation_chat_success(
    authenticated_client: TestClient,
    conversation: Conversation,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    conversation_id = conversation.id

    llm_mock.model = "qwen4-max"

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat",
        json={
            "message": "Hello",
            "temperature": 0.5,
        },
    )

    assert response.status_code == 200

    body = response.json()

    assert body["answer"] == "Mock LLM response"
    assert body["model"] == "qwen4-max"
    assert body["usage"] == 100

    llm_mock.chat.assert_called_once_with(
        messages=[
            LLMMessage(role="user", content="Hello"),
        ],
        temperature=0.5,
    )

    db_session.expire_all()

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert len(messages) == 2

    assert messages[0].role == "user"
    assert messages[0].content == "Hello"
    assert messages[0].status == "completed"

    assert messages[1].role == "assistant"
    assert messages[1].content == "Mock LLM response"
    assert messages[1].status == "completed"
    assert messages[1].model == "qwen4-max"
    assert messages[1].total_tokens == 100


@pytest.mark.parametrize(
    "endpoint",
    [
        "chat",
        "chat/stream",
    ],
)
def test_conversation_busy(
    authenticated_client: TestClient,
    conversation: Conversation,
    db_session: Session,
    llm_mock: MagicMock,
    endpoint: str,
) -> None:
    conversation_id = conversation.id

    llm_mock.model = "test-model"

    message_repository.create_message(
        db=db_session,
        conversation_id=conversation_id,
        role="user",
        content="First question",
    )

    message_repository.create_message(
        db=db_session,
        conversation_id=conversation_id,
        role="assistant",
        content="",
        status="generating",
        model="test-model",
    )

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/{endpoint}",
        json={"message": "Second question"},
    )

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/json")

    body = response.json()

    assert body["code"] == 409
    assert body["message"] == (
        f"Conversation {conversation_id} is already generating a response"
    )

    llm_mock.chat.assert_not_called()
    llm_mock.stream_chat.assert_not_called()

    db_session.expire_all()

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert len(messages) == 2
    assert messages[0].content == "First question"
    assert messages[1].status == "generating"


def test_conversation_stream_chat_success(
    authenticated_client: TestClient,
    conversation: Conversation,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    conversation_id = conversation.id

    llm_mock.model = "test-model"
    llm_mock.stream_chat.return_value = make_chat_stream()

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat/stream",
        json={
            "message": "Hello",
            "temperature": 0.5,
        },
    )

    assert response.status_code == 200

    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"

    assistant_message_id = int(response.headers["x-assistant-message-id"])

    assert assistant_message_id > 0

    events = parse_sse_events(response.text)

    assert events == [
        ("message", {"content": "Hello"}),
        ("message", {"content": " World"}),
        ("done", {"model": "test-model", "usage": 100}),
    ]

    llm_mock.stream_chat.assert_called_once_with(
        messages=[
            LLMMessage(role="user", content="Hello"),
        ],
        temperature=0.5,
    )

    llm_mock.chat.assert_not_called()

    db_session.expire_all()

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert len(messages) == 2

    assert messages[0].role == "user"
    assert messages[0].content == "Hello"
    assert messages[0].status == "completed"

    assert messages[1].id == assistant_message_id
    assert messages[1].role == "assistant"
    assert messages[1].content == "Hello World"
    assert messages[1].status == "completed"
    assert messages[1].model == "test-model"
    assert messages[1].total_tokens == 100


def test_conversation_stream_chat_not_found(
    authenticated_client: TestClient,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    db_session.commit()

    response = authenticated_client.post(
        "/conversations/-1/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 404

    assert response.headers["content-type"].startswith("application/json")

    assert "x-assistant-message-id" not in response.headers

    body = response.json()

    assert body["code"] == 404
    assert body["message"] == "Conversation -1 not found"
    assert body["path"] == "/conversations/-1/chat/stream"

    llm_mock.stream_chat.assert_not_called()
    llm_mock.chat.assert_not_called()


def test_conversation_stream_chat_other_user(
    authenticated_client: TestClient,
    other_conversation: Conversation,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    conversation_id = other_conversation.id

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 404

    assert response.headers["content-type"].startswith("application/json")

    assert response.json()["code"] == 404

    assert "x-assistant-message-id" not in response.headers

    llm_mock.stream_chat.assert_not_called()
    llm_mock.chat.assert_not_called()

    db_session.expire_all()

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert messages == []


def test_conversation_stream_chat_llm_error(
    authenticated_client: TestClient,
    conversation: Conversation,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    conversation_id = conversation.id

    llm_mock.model = "test-model"
    llm_mock.stream_chat.side_effect = LLMError("Provider failed")

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 200

    assistant_message_id = int(response.headers["x-assistant-message-id"])

    events = parse_sse_events(response.text)

    assert events == [
        (
            "error",
            {
                "code": 502,
                "message": "LLM provider request failed",
            },
        ),
    ]

    llm_mock.stream_chat.assert_called_once()

    db_session.expire_all()

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert len(messages) == 2

    assert messages[0].role == "user"
    assert messages[0].status == "completed"

    assert messages[1].id == assistant_message_id
    assert messages[1].role == "assistant"
    assert messages[1].status == "failed"
    assert messages[1].content == ""
    assert messages[1].total_tokens is None


def test_conversation_stream_chat_partial_failure(
    authenticated_client: TestClient,
    conversation: Conversation,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    conversation_id = conversation.id

    llm_mock.model = "test-model"
    llm_mock.stream_chat.return_value = make_broken_chat_stream()

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 200

    assistant_message_id = int(response.headers["x-assistant-message-id"])

    events = parse_sse_events(response.text)

    assert events == [
        ("message", {"content": "Hello"}),
        ("message", {"content": " World"}),
        (
            "error",
            {
                "code": 502,
                "message": "LLM provider request failed",
            },
        ),
    ]

    db_session.expire_all()

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert len(messages) == 2

    assert messages[0].role == "user"
    assert messages[0].status == "completed"

    assert messages[1].id == assistant_message_id
    assert messages[1].role == "assistant"
    assert messages[1].status == "failed"
    assert messages[1].content == "Hello World"
    assert messages[1].total_tokens is None
