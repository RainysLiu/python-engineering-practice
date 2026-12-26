from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from pydantic import HttpUrl, SecretStr

from app.config import Settings
from app.llm.client import LLMClient


@pytest.fixture
def settings() -> Settings:
    return Settings(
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
    settings: Settings,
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

    result = llm_client.chat("Hello")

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

    llm_client.chat("Hello", temperature=0.0)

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

    result = llm_client.chat("Hello")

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
        RuntimeError,
        match="LLM returned empty content",
    ):
        llm_client.chat("Hello")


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

    result = llm_client.chat("Hello")

    assert result.content == "Hello World"
    assert result.total_tokens == 50


def test_close_client(
    settings: Settings,
    openai_mock: MagicMock,
) -> None:
    client = LLMClient(settings)

    client.close()

    openai_mock.close.assert_called_once()
