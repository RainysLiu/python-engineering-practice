from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import Message
from app.repositories import message as message_repository
from app.repositories.message import FinalMessageStatus


@pytest.fixture
def generating_message(
    db_session: Session,
    conversation: Conversation,
) -> Message:
    message = message_repository.create_message(
        db=db_session,
        conversation_id=conversation.id,
        role="assistant",
        content="",
        status="generating",
        model="test-model",
    )

    db_session.commit()

    return message


def test_cancel_message_success(
    authenticated_client: TestClient,
    generating_message: Message,
    db_session: Session,
) -> None:
    conversation_id = generating_message.conversation_id
    message_id = generating_message.id

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/messages/{message_id}/cancel"
    )

    assert response.status_code == 202
    assert response.json() == {
        "message_id": message_id,
        "cancel_requested": True,
    }

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.status == "generating"
    assert message.cancel_requested is True


def test_cancel_message_twice(
    authenticated_client: TestClient,
    generating_message: Message,
) -> None:
    conversation_id = generating_message.conversation_id
    message_id = generating_message.id

    url = f"/conversations/{conversation_id}" f"/messages/{message_id}/cancel"

    first_response = authenticated_client.post(url)
    second_response = authenticated_client.post(url)

    assert first_response.status_code == 202
    assert second_response.status_code == 202

    assert first_response.json() == second_response.json()


@pytest.mark.parametrize(
    "status",
    [
        "completed",
        "failed",
        "cancelled",
    ],
)
def test_cancel_finished_message(
    authenticated_client: TestClient,
    generating_message: Message,
    db_session: Session,
    status: FinalMessageStatus,
) -> None:
    conversation_id = generating_message.conversation_id
    message_id = generating_message.id

    updated = message_repository.finalize_assistant_message(
        db=db_session,
        conversation_id=conversation_id,
        message_id=message_id,
        content="Existing content",
        status=status,
    )

    assert updated is True

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/messages/{message_id}/cancel"
    )

    assert response.status_code == 409
    assert response.json()["code"] == 409

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.status == status
    assert message.content == "Existing content"
    assert message.cancel_requested is False


def test_cancel_other_user_message(
    authenticated_client: TestClient,
    other_conversation: Conversation,
    db_session: Session,
) -> None:
    conversation_id = other_conversation.id

    message = message_repository.create_message(
        db=db_session,
        conversation_id=conversation_id,
        role="assistant",
        content="",
        status="generating",
        model="test-model",
    )

    message_id = message.id

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/messages/{message_id}/cancel"
    )

    assert response.status_code == 404

    db_session.expire_all()

    result = db_session.get(Message, message_id)

    assert result is not None
    assert result.status == "generating"
    assert result.cancel_requested is False


@pytest.mark.parametrize(
    ("cancel_requested", "expected_status"),
    [
        (False, "failed"),
        (True, "cancelled"),
    ],
)
def test_recover_stale_message(
    authenticated_client: TestClient,
    generating_message: Message,
    db_session: Session,
    llm_mock: MagicMock,
    cancel_requested: bool,
    expected_status: str,
) -> None:
    conversation_id = generating_message.conversation_id
    message_id = generating_message.id

    llm_mock.model = "test-model"

    db_session.execute(
        update(Message)
        .where(Message.id == message_id)
        .values(
            heartbeat_at=func.now() - timedelta(minutes=10),
            cancel_requested=cancel_requested,
            content="Partial response",
        )
    )

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat",
        json={"message": "New question"},
    )

    assert response.status_code == 200

    db_session.expire_all()

    old_message = db_session.get(Message, message_id)

    assert old_message is not None
    assert old_message.status == expected_status
    assert old_message.content == "Partial response"

    messages = message_repository.list_messages(
        db=db_session,
        conversation_id=conversation_id,
    )

    assert len(messages) == 3
    assert messages[1].role == "user"
    assert messages[1].content == "New question"
    assert messages[2].role == "assistant"
    assert messages[2].status == "completed"

    llm_mock.chat.assert_called_once()


def test_recover_stale_message_without_heartbeat(
    authenticated_client: TestClient,
    generating_message: Message,
    db_session: Session,
    llm_mock: MagicMock,
) -> None:
    conversation_id = generating_message.conversation_id
    message_id = generating_message.id

    llm_mock.model = "test-model"

    db_session.execute(
        update(Message)
        .where(Message.id == message_id)
        .values(
            heartbeat_at=None,
            created_at=func.now() - timedelta(minutes=10),
        )
    )

    db_session.commit()

    response = authenticated_client.post(
        f"/conversations/{conversation_id}/chat",
        json={"message": "Hello"},
    )

    assert response.status_code == 200

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.status == "failed"

    llm_mock.chat.assert_called_once()
