from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import Message
from app.repositories import message as message_repository


def test_create_message(
    db_session: Session,
    conversation: Conversation,
) -> None:
    message = message_repository.create_message(
        db=db_session,
        conversation_id=conversation.id,
        role="user",
        content="Hello",
    )

    assert message.id is not None

    db_session.refresh(message)

    assert message.conversation_id == conversation.id
    assert message.role == "user"
    assert message.content == "Hello"
    assert message.status == "completed"
    assert message.model is None
    assert message.total_tokens is None
    assert message.created_at is not None


def test_list_messages(
    db_session: Session,
    conversation: Conversation,
) -> None:
    first = message_repository.create_message(
        db_session,
        conversation.id,
        role="user",
        content="Hello",
    )

    second = message_repository.create_message(
        db_session,
        conversation.id,
        role="assistant",
        content="Hi",
        model="test-model",
        total_tokens=20,
    )

    third = message_repository.create_message(
        db_session,
        conversation.id,
        role="user",
        content="How are you?",
    )

    results = message_repository.list_messages(
        db_session,
        conversation.id,
    )

    assert len(results) == 3

    assert [item.id for item in results] == [
        first.id,
        second.id,
        third.id,
    ]

    assert results[1].model == "test-model"
    assert results[1].total_tokens == 20


def test_list_completed_messages(
    db_session: Session,
    conversation: Conversation,
) -> None:
    completed = message_repository.create_message(
        db_session,
        conversation.id,
        role="user",
        content="Hello",
    )

    message_repository.create_message(
        db_session,
        conversation.id,
        role="assistant",
        content="",
        status="generating",
    )

    message_repository.create_message(
        db_session,
        conversation.id,
        role="assistant",
        content="",
        status="failed",
    )

    message_repository.create_message(
        db_session,
        conversation.id,
        role="assistant",
        content="Partial response",
        status="cancelled",
    )

    all_messages = message_repository.list_messages(
        db_session,
        conversation.id,
    )

    completed_messages = message_repository.list_completed_messages(
        db_session,
        conversation.id,
    )

    assert len(all_messages) == 4
    assert len(completed_messages) == 1
    assert completed_messages[0].id == completed.id


def test_update_message(
    db_session: Session,
    conversation: Conversation,
) -> None:
    message = message_repository.create_message(
        db_session,
        conversation.id,
        role="assistant",
        content="",
        status="generating",
        model="test-model",
    )

    message_id = message.id

    message_repository.update_message(
        db=db_session,
        message=message,
        content="Hello, world!",
        status="completed",
        total_tokens=100,
    )

    db_session.expunge(message)

    result = db_session.get(Message, message_id)

    assert result is not None
    assert result is not message
    assert result.content == "Hello, world!"
    assert result.status == "completed"
    assert result.total_tokens == 100
    assert result.model == "test-model"
