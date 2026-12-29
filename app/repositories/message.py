from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.message import Message

type MessageRole = Literal["system", "user", "assistant"]

type MessageStatus = Literal[
    "generating",
    "completed",
    "failed",
    "cancelled",
]


def create_message(
    db: Session,
    conversation_id: int,
    role: MessageRole,
    content: str,
    status: MessageStatus = "completed",
    model: str | None = None,
    total_tokens: int | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        status=status,
        model=model,
        total_tokens=total_tokens,
    )

    db.add(message)
    db.flush()

    return message


def list_messages(
    db: Session,
    conversation_id: int,
) -> list[Message]:
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.asc())
    )

    return list(db.scalars(stmt).all())


def list_completed_messages(
    db: Session,
    conversation_id: int,
) -> list[Message]:
    stmt = (
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.status == "completed",
        )
        .order_by(Message.id.asc())
    )

    return list(db.scalars(stmt).all())


def update_message(
    db: Session,
    message: Message,
    content: str,
    status: MessageStatus,
    total_tokens: int | None = None,
) -> None:
    message.content = content
    message.status = status
    message.total_tokens = total_tokens

    db.flush()
