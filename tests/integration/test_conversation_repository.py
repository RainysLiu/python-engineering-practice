from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import Message
from app.models.user import User
from app.repositories import conversation as conversation_repository
from app.repositories import message as message_repository


def test_create_conversation(
    db_session: Session,
    current_user: User,
) -> None:
    conversation = conversation_repository.create_conversation(
        db=db_session,
        user_id=current_user.id,
        title="Python Learning",
    )

    assert conversation.id is not None
    assert conversation.user_id == current_user.id
    assert conversation.title == "Python Learning"
    assert conversation.created_at is not None
    assert conversation.updated_at is not None


def test_get_conversation_by_id(
    db_session: Session,
    current_user: User,
    conversation: Conversation,
) -> None:
    result = conversation_repository.get_conversation_by_id(
        db=db_session,
        conversation_id=conversation.id,
        user_id=current_user.id,
    )

    assert result is not None
    assert result.id == conversation.id
    assert result.title == conversation.title


def test_get_conversation_wrong_user(
    db_session: Session,
    other_user: User,
    conversation: Conversation,
) -> None:
    result = conversation_repository.get_conversation_by_id(
        db=db_session,
        conversation_id=conversation.id,
        user_id=other_user.id,
    )

    assert result is None


def test_list_conversations(
    db_session: Session,
    current_user: User,
    other_user: User,
) -> None:
    first = conversation_repository.create_conversation(
        db_session, current_user.id, "First"
    )

    second = conversation_repository.create_conversation(
        db_session, current_user.id, "Second"
    )

    third = conversation_repository.create_conversation(
        db_session, current_user.id, "Third"
    )

    conversation_repository.create_conversation(db_session, other_user.id, "Other User")

    first.updated_at = datetime(2026, 1, 1, tzinfo=UTC)
    second.updated_at = datetime(2026, 1, 2, tzinfo=UTC)
    third.updated_at = datetime(2026, 1, 2, tzinfo=UTC)

    db_session.flush()

    results = conversation_repository.list_conversations(
        db=db_session,
        user_id=current_user.id,
    )

    assert [item.id for item in results] == [
        third.id,
        second.id,
        first.id,
    ]

    page = conversation_repository.list_conversations(
        db=db_session,
        user_id=current_user.id,
        offset=1,
        limit=1,
    )

    assert len(page) == 1
    assert page[0].id == second.id


def test_update_conversation_time(
    db_session: Session,
    conversation: Conversation,
) -> None:
    old_time = datetime(2020, 1, 1, tzinfo=UTC)

    conversation.updated_at = old_time
    db_session.flush()

    conversation_repository.update_conversation_time(
        db=db_session,
        conversation=conversation,
    )

    db_session.refresh(conversation)

    assert conversation.updated_at > old_time


def test_delete_conversation_cascade(
    db_session: Session,
    conversation: Conversation,
) -> None:
    message = message_repository.create_message(
        db=db_session,
        conversation_id=conversation.id,
        role="user",
        content="Hello",
    )

    conversation_id = conversation.id
    message_id = message.id

    conversation_repository.delete_conversation(
        db=db_session,
        conversation=conversation,
    )

    db_session.expire_all()

    assert db_session.get(Conversation, conversation_id) is None
    assert db_session.get(Message, message_id) is None
