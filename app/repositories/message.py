from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.message import Message

type MessageRole = Literal["system", "user", "assistant"]

type MessageStatus = Literal[
    "generating",
    "completed",
    "failed",
    "cancelled",
]

type FinalMessageStatus = Literal[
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


def finalize_assistant_message(
    db: Session,
    conversation_id: int,
    message_id: int,
    content: str,
    status: FinalMessageStatus,
    total_tokens: int | None = None,
) -> bool:
    stmt = (
        update(Message)
        .where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
            Message.status == "generating",
        )
        .values(
            content=content,
            status=status,
            total_tokens=total_tokens,
        )
        .returning(Message.id)
    )

    updated_id = db.scalar(stmt)

    return updated_id is not None
