import pytest
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.user import User
from app.repositories import conversation as conversation_repository


@pytest.fixture
def test_user(db_session: Session) -> User:
    user = User(
        username="integration_user",
        email="integration_user@example.com",
    )

    db_session.add(user)
    db_session.flush()

    return user


@pytest.fixture
def another_user(db_session: Session) -> User:
    user = User(
        username="another_user",
        email="another_user@example.com",
    )

    db_session.add(user)
    db_session.flush()

    return user


@pytest.fixture
def conversation(
    db_session: Session,
    test_user: User,
) -> Conversation:
    return conversation_repository.create_conversation(
        db=db_session,
        user_id=test_user.id,
        title="Test Conversation",
    )
