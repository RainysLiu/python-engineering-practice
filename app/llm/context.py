from collections.abc import Sequence

from app.llm.schemas import LLMMessage
from app.models.message import Message


def build_context(
    history: Sequence[Message],
    current_message: str,
    system_prompt: str | None = None,
) -> list[LLMMessage]:
    messages: list[LLMMessage] = []

    if system_prompt:
        messages.append(
            LLMMessage(
                role="system",
                content=system_prompt,
            )
        )

    pending_user: Message | None = None

    for message in history:
        if message.role == "user":
            pending_user = message if message.status == "completed" else None
            continue

        if message.role == "assistant":
            if pending_user is not None and message.status == "completed":
                messages.append(
                    LLMMessage(
                        role="user",
                        content=pending_user.content,
                    )
                )

                messages.append(
                    LLMMessage(
                        role="assistant",
                        content=message.content,
                    )
                )

            pending_user = None

    messages.append(
        LLMMessage(
            role="user",
            content=current_message,
        )
    )

    return messages
