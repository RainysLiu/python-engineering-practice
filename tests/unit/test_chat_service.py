from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest

from app.llm.exceptions import LLMTimeoutError
from app.llm.schemas import LLMMessage, LLMStreamChunk
from app.schemas.chat import (
    ChatRequest,
    ChatStreamDone,
    ChatStreamMessage,
)
from app.services.chat import ChatService


@pytest.fixture
def chat_service(llm_mock: MagicMock) -> ChatService:
    llm_mock.model = "test-model"

    return ChatService(llm_mock)


def test_stream_chat_success(
    chat_service: ChatService,
    llm_mock: MagicMock,
) -> None:
    llm_mock.stream_chat.return_value = iter(
        [
            LLMStreamChunk(content="Hello"),
            LLMStreamChunk(content=" World"),
            LLMStreamChunk(total_tokens=100),
        ]
    )

    request = ChatRequest(
        message="Hello",
        temperature=0.5,
    )

    events = list(chat_service.stream_chat(request))

    assert events == [
        ChatStreamMessage(content="Hello"),
        ChatStreamMessage(content=" World"),
        ChatStreamDone(model="test-model", usage=100),
    ]

    llm_mock.stream_chat.assert_called_once_with(
        messages=[
            LLMMessage(role="user", content="Hello"),
        ],
        temperature=0.5,
    )


def test_stream_chat_without_usage(
    chat_service: ChatService,
    llm_mock: MagicMock,
) -> None:
    llm_mock.stream_chat.return_value = iter(
        [
            LLMStreamChunk(content="Hello"),
        ]
    )

    request = ChatRequest(message="Hello")

    events = list(chat_service.stream_chat(request))

    assert events == [
        ChatStreamMessage(content="Hello"),
        ChatStreamDone(model="test-model", usage=None),
    ]


def test_stream_chat_error(
    chat_service: ChatService,
    llm_mock: MagicMock,
) -> None:
    error = LLMTimeoutError("LLM request timed out")

    def broken_stream() -> Iterator[LLMStreamChunk]:
        yield LLMStreamChunk(content="Hello")
        raise error

    llm_mock.stream_chat.return_value = broken_stream()

    request = ChatRequest(message="Hello")

    generator = chat_service.stream_chat(request)

    assert next(generator) == ChatStreamMessage(content="Hello")

    with pytest.raises(LLMTimeoutError) as exc_info:
        next(generator)

    assert exc_info.value is error

    with pytest.raises(StopIteration):
        next(generator)
