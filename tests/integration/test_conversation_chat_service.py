from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from sqlalchemy import func, update
from sqlalchemy.orm import Session, sessionmaker

from app.models.conversation import Conversation
from app.models.message import Message
from app.models.user import User
from app.schemas.chat import ChatRequest, ChatStreamCancelled, ChatStreamMessage
from app.services import conversation_chat
from app.services.conversation_chat import ConversationChatService
from tests.helpers.chat import make_chat_stream


@pytest.fixture
def conversation_chat_service(
    db_session_factory: sessionmaker[Session],
    llm_mock: MagicMock,
) -> ConversationChatService:
    return ConversationChatService(
        session_factory=db_session_factory,
        llm_client=llm_mock,
    )


def test_stream_chat_cancel_during_generation(
    conversation_chat_service: ConversationChatService,
    conversation: Conversation,
    current_user: User,
    db_session: Session,
    llm_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        conversation_chat,
        "CANCELLATION_CHECK_INTERVAL",
        0.0,
    )

    conversation_id = conversation.id
    user_id = current_user.id

    llm_mock.model = "test-model"
    llm_mock.stream_chat.return_value = make_chat_stream()

    db_session.commit()

    message_id, events = conversation_chat_service.stream_chat(
        conversation_id=conversation_id,
        user_id=user_id,
        request=ChatRequest(message="Hello"),
    )

    first_event = next(events)

    assert isinstance(first_event, ChatStreamMessage)
    assert first_event.content == "Hello"

    conversation_chat_service.cancel_message(
        conversation_id=conversation_id,
        message_id=message_id,
        user_id=user_id,
    )

    cancelled_event = next(events)

    assert isinstance(cancelled_event, ChatStreamCancelled)
    assert cancelled_event.message_id == message_id

    with pytest.raises(StopIteration):
        next(events)

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.status == "cancelled"
    assert message.cancel_requested is True
    assert message.content == "Hello"
    assert message.total_tokens is None


def test_stream_chat_cancel_before_completion(
    conversation_chat_service: ConversationChatService,
    conversation: Conversation,
    current_user: User,
    db_session: Session,
    llm_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        conversation_chat,
        "CANCELLATION_CHECK_INTERVAL",
        float("inf"),
    )

    conversation_id = conversation.id
    user_id = current_user.id

    llm_mock.model = "test-model"
    llm_mock.stream_chat.return_value = make_chat_stream()

    db_session.commit()

    message_id, events = conversation_chat_service.stream_chat(
        conversation_id=conversation_id,
        user_id=user_id,
        request=ChatRequest(message="Hello"),
    )

    first_event = next(events)
    second_event = next(events)

    assert isinstance(first_event, ChatStreamMessage)
    assert isinstance(second_event, ChatStreamMessage)

    assert first_event.content == "Hello"
    assert second_event.content == " World"

    conversation_chat_service.cancel_message(
        conversation_id=conversation_id,
        message_id=message_id,
        user_id=user_id,
    )

    cancelled_event = next(events)

    assert isinstance(cancelled_event, ChatStreamCancelled)
    assert cancelled_event.message_id == message_id

    with pytest.raises(StopIteration):
        next(events)

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.status == "cancelled"
    assert message.cancel_requested is True
    assert message.content == "Hello World"


def test_stream_chat_updates_heartbeat(
    conversation_chat_service: ConversationChatService,
    conversation: Conversation,
    current_user: User,
    db_session: Session,
    llm_mock: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        conversation_chat,
        "HEARTBEAT_INTERVAL",
        0.0,
    )

    conversation_id = conversation.id
    user_id = current_user.id

    llm_mock.model = "test-model"
    llm_mock.stream_chat.return_value = make_chat_stream()

    db_session.commit()

    message_id, events = conversation_chat_service.stream_chat(
        conversation_id=conversation_id,
        user_id=user_id,
        request=ChatRequest(message="Hello"),
    )

    first_event = next(events)

    assert isinstance(first_event, ChatStreamMessage)

    db_session.execute(
        update(Message)
        .where(Message.id == message_id)
        .values(
            heartbeat_at=func.now() - timedelta(minutes=1),
        )
    )

    db_session.commit()
    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.heartbeat_at is not None

    old_heartbeat = message.heartbeat_at

    db_session.commit()

    second_event = next(events)

    assert isinstance(second_event, ChatStreamMessage)

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.heartbeat_at is not None
    assert message.heartbeat_at > old_heartbeat
    assert message.status == "generating"

    db_session.commit()

    list(events)

    db_session.expire_all()

    message = db_session.get(Message, message_id)

    assert message is not None
    assert message.status == "completed"
