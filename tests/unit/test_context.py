import pytest

from app.llm.context import build_context
from app.llm.schemas import LLMMessage
from app.models.message import Message


def make_message(
    role: str,
    content: str,
    status: str = "completed",
) -> Message:
    return Message(
        conversation_id=1,
        role=role,
        content=content,
        status=status,
    )


def test_build_context_empty_history() -> None:
    result = build_context(
        history=[],
        current_message="Hello",
    )

    assert result == [
        LLMMessage(role="user", content="Hello"),
    ]


def test_build_context_with_system_prompt() -> None:
    result = build_context(
        history=[],
        current_message="Hello",
        system_prompt="You are an AI assistant.",
    )

    assert result == [
        LLMMessage(
            role="system",
            content="You are an AI assistant.",
        ),
        LLMMessage(role="user", content="Hello"),
    ]


def test_build_context_with_history() -> None:
    history = [
        make_message("user", "My name is Ang."),
        make_message("assistant", "Hello, Ang."),
        make_message("user", "I live in Xi'an."),
        make_message("assistant", "I understand."),
    ]

    result = build_context(
        history=history,
        current_message="Where do I live?",
    )

    assert result == [
        LLMMessage(role="user", content="My name is Ang."),
        LLMMessage(role="assistant", content="Hello, Ang."),
        LLMMessage(role="user", content="I live in Xi'an."),
        LLMMessage(role="assistant", content="I understand."),
        LLMMessage(role="user", content="Where do I live?"),
    ]


@pytest.mark.parametrize(
    "status",
    [
        "failed",
        "cancelled",
        "generating",
    ],
)
def test_build_context_excludes_incomplete_turns(
    status: str,
) -> None:
    history = [
        make_message("user", "A"),
        make_message("assistant", "B"),
        make_message("user", "C"),
        make_message("assistant", "Partial response", status),
        make_message("user", "D"),
        make_message("assistant", "E"),
    ]

    result = build_context(
        history=history,
        current_message="F",
    )

    assert result == [
        LLMMessage(role="user", content="A"),
        LLMMessage(role="assistant", content="B"),
        LLMMessage(role="user", content="D"),
        LLMMessage(role="assistant", content="E"),
        LLMMessage(role="user", content="F"),
    ]


def test_build_context_excludes_unanswered_message() -> None:
    history = [
        make_message("user", "A"),
        make_message("assistant", "B"),
        make_message("user", "C"),
    ]

    result = build_context(
        history=history,
        current_message="D",
    )

    assert result == [
        LLMMessage(role="user", content="A"),
        LLMMessage(role="assistant", content="B"),
        LLMMessage(role="user", content="D"),
    ]
