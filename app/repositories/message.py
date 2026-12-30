from datetime import timedelta
from typing import Literal

from sqlalchemy import case, func, select, update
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
        heartbeat_at=func.now() if status == "generating" else None,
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
    stmt = update(Message).where(
        Message.id == message_id,
        Message.conversation_id == conversation_id,
        Message.role == "assistant",
        Message.status == "generating",
    )

    if status == "completed":
        stmt = stmt.where(
            Message.cancel_requested.is_(False),
        )

    stmt = stmt.values(
        content=content,
        status=status,
        total_tokens=total_tokens,
    ).returning(Message.id)

    result = db.execute(stmt).scalar_one_or_none()

    return result is not None


def request_message_cancellation(
    db: Session,
    conversation_id: int,
    message_id: int,
) -> bool:
    stmt = (
        update(Message)
        .where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
            Message.status == "generating",
            Message.cancel_requested.is_(False),
        )
        .values(cancel_requested=True)
        .returning(Message.id)
    )

    result = db.execute(stmt).scalar_one_or_none()

    return result is not None


def is_cancellation_requested(
    db: Session,
    conversation_id: int,
    message_id: int,
) -> bool:
    stmt = select(Message.cancel_requested).where(
        Message.id == message_id,
        Message.conversation_id == conversation_id,
        Message.role == "assistant",
        Message.status == "generating",
    )

    result = db.execute(stmt).scalar_one_or_none()

    return result is True


def update_message_heartbeat(
    db: Session,
    conversation_id: int,
    message_id: int,
) -> bool:
    stmt = (
        update(Message)
        .where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
            Message.status == "generating",
            Message.cancel_requested.is_(False),
        )
        .values(
            heartbeat_at=func.now(),
        )
        .returning(Message.id)
    )

    result = db.execute(stmt).scalar_one_or_none()

    return result is not None


def recover_stale_messages(
    db: Session,
    conversation_id: int,
    timeout_seconds: int,
) -> int:
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    last_active_at = func.coalesce(
        Message.heartbeat_at,
        Message.created_at,
    )

    timeout = timedelta(seconds=timeout_seconds)

    stmt = (
        update(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "assistant",
            Message.status == "generating",
            last_active_at < func.now() - timeout,
        )
        .values(
            status=case(
                (Message.cancel_requested.is_(True), "cancelled"),
                else_="failed",
            ),
        )
        .returning(Message.id)
    )

    recovered_ids = db.execute(stmt).scalars().all()

    return len(recovered_ids)
