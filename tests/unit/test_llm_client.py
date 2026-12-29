from collections.abc import Generator
from unittest.mock import MagicMock, patch

import httpx2
import pytest
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)
from pydantic import HttpUrl, SecretStr

from app.core.config import LLMConfig
from app.llm.client import LLMClient
from app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)
from app.llm.schemas import LLMMessage, LLMStreamChunk


@pytest.fixture
def settings() -> LLMConfig:
    return LLMConfig(
        llm_api_key=SecretStr("fake-api-key"),
        llm_base_url=HttpUrl("https://example.com/v1"),
        llm_model="test-model",
        llm_timeout=30.0,
        llm_max_retries=2,
        llm_temperature=0.7,
    )


@pytest.fixture
def openai_mock() -> Generator[MagicMock, None, None]:
    with patch("app.llm.client.OpenAI") as mock_openai:
        yield mock_openai.return_value


@pytest.fixture
def llm_client(
    settings: LLMConfig,
    openai_mock: MagicMock,
) -> Generator[LLMClient, None, None]:
    client = LLMClient(settings)

    try:
        yield client
    finally:
        client.close()


def make_chunk(content: str | None) -> MagicMock:
    chunk = MagicMock()
    chunk.usage = None
    chunk.choices = [MagicMock()]
    chunk.choices[0].delta.content = content

    return chunk


def make_messages(
    content: str = "Hello",
) -> list[LLMMessage]:
    return [
        LLMMessage(
            role="user",
            content=content,
        )
    ]


def make_usage_chunk(total_tokens: int) -> MagicMock:
    chunk = MagicMock()
    chunk.choices = []
    chunk.usage.total_tokens = total_tokens

    return chunk


def make_stream(chunks: list[MagicMock]) -> MagicMock:
    stream = MagicMock()
    stream.__iter__.return_value = iter(chunks)

    return stream


def test_chat_success(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    chunks = [
        make_chunk("Hello"),
        make_chunk(" "),
        make_chunk("World"),
        make_usage_chunk(100),
    ]

    stream = make_stream(chunks)

    openai_mock.chat.completions.create.return_value = stream

    result = llm_client.chat(make_messages())

    assert result.content == "Hello World"
    assert result.model == "test-model"
    assert result.total_tokens == 100

    openai_mock.chat.completions.create.assert_called_once_with(
        model="test-model",
        messages=[
            {
                "role": "user",
                "content": "Hello",
            }
        ],
        temperature=0.7,
        stream=True,
        stream_options={"include_usage": True},
    )


def test_chat_zero_temperature(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream([make_chunk("Hello")])

    openai_mock.chat.completions.create.return_value = stream

    llm_client.chat(make_messages(), temperature=0.0)

    kwargs = openai_mock.chat.completions.create.call_args.kwargs

    assert kwargs["temperature"] == 0.0


def test_chat_without_usage(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream(
        [
            make_chunk("Hello"),
            make_chunk(" World"),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    result = llm_client.chat(make_messages())

    assert result.content == "Hello World"
    assert result.total_tokens is None


def test_chat_empty_content(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream(
        [
            make_chunk(None),
            make_chunk(""),
            make_usage_chunk(10),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    with pytest.raises(
        LLMResponseError,
        match="LLM returned empty content",
    ):
        llm_client.chat(make_messages())


def test_chat_skip_empty_chunks(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream(
        [
            make_chunk(None),
            make_chunk("Hello"),
            make_chunk(""),
            make_chunk(" World"),
            make_usage_chunk(50),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    result = llm_client.chat(make_messages())

    assert result.content == "Hello World"
    assert result.total_tokens == 50


def test_close_client(
    settings: LLMConfig,
    openai_mock: MagicMock,
) -> None:
    client = LLMClient(settings)

    client.close()

    openai_mock.close.assert_called_once()


def make_request() -> httpx2.Request:
    return httpx2.Request(
        method="POST",
        url="https://example.com/v1/chat/completions",
    )


def test_chat_timeout(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    error = APITimeoutError(request=make_request())

    openai_mock.chat.completions.create.side_effect = error

    with pytest.raises(LLMTimeoutError) as exc_info:
        llm_client.chat(make_messages())

    assert exc_info.value.__cause__ is error

    openai_mock.chat.completions.create.assert_called_once()


def make_response(status_code: int) -> httpx2.Response:
    return httpx2.Response(
        status_code=status_code,
        request=make_request(),
    )


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        pytest.param(
            APIConnectionError(request=make_request()),
            LLMConnectionError,
            id="connection-error",
        ),
        pytest.param(
            RateLimitError(
                "Rate limit exceeded",
                response=make_response(429),
                body=None,
            ),
            LLMRateLimitError,
            id="rate-limit-error",
        ),
        pytest.param(
            AuthenticationError(
                "Invalid API key",
                response=make_response(401),
                body=None,
            ),
            LLMAuthenticationError,
            id="authentication-error",
        ),
        pytest.param(
            APIError(
                "Unknown API error",
                request=make_request(),
                body=None,
            ),
            LLMError,
            id="generic-api-error",
        ),
    ],
)
def test_chat_sdk_error(
    llm_client: LLMClient,
    openai_mock: MagicMock,
    error: APIError,
    expected_error: type[LLMError],
) -> None:
    openai_mock.chat.completions.create.side_effect = error

    with pytest.raises(expected_error) as exc_info:
        llm_client.chat(make_messages())

    assert type(exc_info.value) is expected_error
    assert exc_info.value.__cause__ is error

    openai_mock.chat.completions.create.assert_called_once()


def make_broken_stream(
    error: Exception,
) -> Generator[MagicMock, None, None]:
    yield make_chunk("Hello")
    yield make_chunk(" World")

    raise error


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        pytest.param(
            httpx2.ReadTimeout(
                "Read timed out",
                request=make_request(),
            ),
            LLMTimeoutError,
            id="stream-read-timeout",
        ),
        pytest.param(
            httpx2.ReadError(
                "Connection interrupted",
                request=make_request(),
            ),
            LLMConnectionError,
            id="stream-read-error",
        ),
    ],
)
def test_chat_stream_error(
    llm_client: LLMClient,
    openai_mock: MagicMock,
    error: httpx2.TransportError,
    expected_error: type[LLMError],
) -> None:
    stream = MagicMock()
    stream.__iter__.return_value = make_broken_stream(error)

    openai_mock.chat.completions.create.return_value = stream

    with pytest.raises(expected_error) as exc_info:
        llm_client.chat(make_messages())

    assert type(exc_info.value) is expected_error
    assert exc_info.value.__cause__ is error

    openai_mock.chat.completions.create.assert_called_once()
    stream.__enter__.assert_called_once()
    stream.__exit__.assert_called_once()


def test_chat_unexpected_error(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    error = AttributeError("Unexpected programming error")

    openai_mock.chat.completions.create.side_effect = error

    with pytest.raises(AttributeError) as exc_info:
        llm_client.chat(make_messages())

    assert exc_info.value is error


def test_stream_chat_success(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream(
        [
            make_chunk("Hello"),
            make_chunk(" "),
            make_chunk("World"),
            make_usage_chunk(100),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    chunks = list(llm_client.stream_chat(make_messages("Hello")))

    assert chunks == [
        LLMStreamChunk(content="Hello"),
        LLMStreamChunk(content=" "),
        LLMStreamChunk(content="World"),
        LLMStreamChunk(total_tokens=100),
    ]

    stream.__enter__.assert_called_once()
    stream.__exit__.assert_called_once()


def test_stream_chat_lazy_execution(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream(
        [
            make_chunk("Hello"),
            make_chunk("World"),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    generator = llm_client.stream_chat(make_messages())

    openai_mock.chat.completions.create.assert_not_called()

    first_chunk = next(generator)

    assert first_chunk.content == "Hello"

    openai_mock.chat.completions.create.assert_called_once()

    remaining_chunks = list(generator)

    assert remaining_chunks == [
        LLMStreamChunk(content="World"),
    ]


def test_stream_chat_read_error(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    error = httpx2.ReadTimeout(
        "Stream timeout",
        request=make_request(),
    )

    def broken_stream() -> Generator[MagicMock, None, None]:
        yield make_chunk("Hello")
        raise error

    stream = MagicMock()
    stream.__iter__.return_value = broken_stream()

    openai_mock.chat.completions.create.return_value = stream

    generator = llm_client.stream_chat(make_messages("Hello"))

    first_chunk = next(generator)

    assert first_chunk.content == "Hello"

    with pytest.raises(LLMTimeoutError) as exc_info:
        next(generator)

    assert exc_info.value.__cause__ is error

    stream.__exit__.assert_called_once()


def test_stream_chat_early_close(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    stream = make_stream(
        [
            make_chunk("Hello"),
            make_chunk("World"),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    generator = llm_client.stream_chat(make_messages())

    first_chunk = next(generator)

    assert first_chunk.content == "Hello"

    stream.__exit__.assert_not_called()

    assert isinstance(generator, Generator)

    generator.close()

    stream.__exit__.assert_called_once()

    with pytest.raises(StopIteration):
        next(generator)


def test_chat_with_history(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    messages = [
        LLMMessage(role="system", content="You are an assistant."),
        LLMMessage(role="user", content="My name is Ang."),
        LLMMessage(role="assistant", content="Hello, Ang."),
        LLMMessage(role="user", content="What is my name?"),
    ]

    stream = make_stream(
        [
            make_chunk("Your name is Ang."),
            make_usage_chunk(50),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    result = llm_client.chat(messages)

    assert result.content == "Your name is Ang."
    assert result.total_tokens == 50

    kwargs = openai_mock.chat.completions.create.call_args.kwargs

    assert kwargs["messages"] == [
        {"role": "system", "content": "You are an assistant."},
        {"role": "user", "content": "My name is Ang."},
        {"role": "assistant", "content": "Hello, Ang."},
        {"role": "user", "content": "What is my name?"},
    ]


def test_stream_chat_with_history(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    messages = [
        LLMMessage(role="user", content="Hello"),
        LLMMessage(role="assistant", content="Hi"),
        LLMMessage(role="user", content="How are you?"),
    ]

    stream = make_stream(
        [
            make_chunk("I am"),
            make_chunk(" fine."),
            make_usage_chunk(30),
        ]
    )

    openai_mock.chat.completions.create.return_value = stream

    chunks = list(llm_client.stream_chat(messages))

    assert chunks == [
        LLMStreamChunk(content="I am"),
        LLMStreamChunk(content=" fine."),
        LLMStreamChunk(total_tokens=30),
    ]

    kwargs = openai_mock.chat.completions.create.call_args.kwargs

    assert kwargs["messages"] == [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
        {"role": "user", "content": "How are you?"},
    ]


def test_chat_does_not_mutate_messages(
    llm_client: LLMClient,
    openai_mock: MagicMock,
) -> None:
    messages = [
        LLMMessage(role="user", content="Hello"),
        LLMMessage(role="assistant", content="Hi"),
    ]

    original_messages = [message.model_copy(deep=True) for message in messages]

    stream = make_stream([make_chunk("Test response")])

    openai_mock.chat.completions.create.return_value = stream

    llm_client.chat(messages)

    assert messages == original_messages
