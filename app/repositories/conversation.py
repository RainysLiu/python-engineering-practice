from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation


def create_conversation(
    db: Session,
    user_id: int,
    title: str,
) -> Conversation:
    conversation = Conversation(
        user_id=user_id,
        title=title,
    )

    db.add(conversation)
    db.flush()

    return conversation


def get_conversation_by_id(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> Conversation | None:
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    )

    return db.scalar(stmt)


def list_conversations(
    db: Session,
    user_id: int,
    offset: int = 0,
    limit: int = 20,
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(
            Conversation.updated_at.desc(),
            Conversation.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )

    return list(db.scalars(stmt).all())


def update_conversation_time(
    db: Session,
    conversation: Conversation,
) -> None:
    conversation.updated_at = datetime.now(UTC)

    db.flush()


def delete_conversation(
    db: Session,
    conversation: Conversation,
) -> None:
    db.delete(conversation)
    db.flush()
