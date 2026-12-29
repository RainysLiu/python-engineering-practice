import json
from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)
from app.llm.schemas import LLMMessage, LLMStreamChunk


def test_chat_success(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": 0.7,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "answer": "Mock LLM response",
        "model": "qwen4-max",
        "usage": 100,
    }

    llm_mock.chat.assert_called_once_with(
        messages=[LLMMessage(role="user", content="Hello")],
        temperature=0.7,
    )


def test_chat_default_temperature(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat",
        json={"message": "Hello"},
    )

    assert response.status_code == 200

    llm_mock.chat.assert_called_once_with(
        messages=[LLMMessage(role="user", content="Hello")],
        temperature=None,
    )


def test_chat_zero_temperature(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": 0.0,
        },
    )

    assert response.status_code == 200

    llm_mock.chat.assert_called_once_with(
        messages=[LLMMessage(role="user", content="Hello")],
        temperature=0.0,
    )


@pytest.mark.parametrize("temperature", [-0.1, 2.0, 3.0])
def test_chat_invalid_temperature(
    client: TestClient,
    llm_mock: MagicMock,
    temperature: float,
) -> None:
    response = client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": temperature,
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == 422

    llm_mock.chat.assert_not_called()


class UnknownLLMError(LLMError):
    pass


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_message"),
    [
        pytest.param(
            LLMTimeoutError("Mock upstream timeout"),
            504,
            "LLM request timed out",
            id="timeout",
        ),
        pytest.param(
            LLMConnectionError("Mock connection error"),
            503,
            "LLM service unavailable",
            id="connection",
        ),
        pytest.param(
            LLMRateLimitError("Mock rate limit"),
            503,
            "LLM service temporarily busy",
            id="rate_limit",
        ),
        pytest.param(
            LLMAuthenticationError("Mock auth error"),
            500,
            "LLM service configuration error",
            id="auth",
        ),
        pytest.param(
            LLMResponseError("Mock response error"),
            502,
            "Invalid response from LLM service",
            id="response",
        ),
        pytest.param(
            LLMError("Mock error"), 502, "LLM provider request failed", id="generic"
        ),
        pytest.param(
            UnknownLLMError("Mock unknown error"),
            502,
            "LLM provider request failed",
            id="unknown",
        ),
    ],
)
def test_chat_timeout(
    client: TestClient,
    llm_mock: MagicMock,
    error: LLMError,
    expected_status: int,
    expected_message: str,
) -> None:
    llm_mock.chat.side_effect = error

    response = client.post("/chat", json={"message": "Hello"})

    assert response.status_code == expected_status
    assert response.json() == {
        "code": expected_status,
        "message": expected_message,
        "path": "/chat",
    }
    llm_mock.chat.assert_called_once_with(
        messages=[LLMMessage(role="user", content="Hello")], temperature=None
    )


def test_stream_chat_success(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    llm_mock.model = "test-model"

    llm_mock.stream_chat.return_value = iter(
        [
            LLMStreamChunk(content="Hello"),
            LLMStreamChunk(content="\n世界"),
            LLMStreamChunk(total_tokens=100),
        ]
    )

    response = client.post(
        "/chat/stream",
        json={
            "message": "Hello",
            "temperature": 0.5,
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"

    assert response.text.endswith("\n\n")

    events = response.text.removesuffix("\n\n").split("\n\n")

    assert len(events) == 3

    assert events[0].startswith("event: message\n")
    assert events[1].startswith("event: message\n")
    assert events[2].startswith("event: done\n")

    assert json.loads(events[0].split("data: ", 1)[1]) == {
        "content": "Hello",
    }

    assert json.loads(events[1].split("data: ", 1)[1]) == {
        "content": "\n世界",
    }

    assert json.loads(events[2].split("data: ", 1)[1]) == {
        "model": "test-model",
        "usage": 100,
    }

    llm_mock.stream_chat.assert_called_once_with(
        messages=[LLMMessage(role="user", content="Hello")],
        temperature=0.5,
    )


def test_stream_chat_invalid_temperature(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    response = client.post(
        "/chat/stream",
        json={
            "message": "Hello",
            "temperature": 3.0,
        },
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")

    body = response.json()

    assert body["code"] == 422
    assert body["message"] == "Request validation failed"
    assert body["path"] == "/chat/stream"

    llm_mock.stream_chat.assert_not_called()


def test_stream_chat_error(
    client: TestClient,
    llm_mock: MagicMock,
) -> None:
    def broken_stream() -> Iterator[LLMStreamChunk]:
        yield LLMStreamChunk(content="Hello")
        raise LLMTimeoutError("LLM request timed out")

    llm_mock.stream_chat.return_value = broken_stream()

    response = client.post(
        "/chat/stream",
        json={"message": "Hello"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    assert response.text.endswith("\n\n")

    events = response.text.removesuffix("\n\n").split("\n\n")

    assert len(events) == 2

    assert events[0].startswith("event: message\n")
    assert events[1].startswith("event: error\n")

    assert json.loads(events[0].split("data: ", 1)[1]) == {
        "content": "Hello",
    }

    assert json.loads(events[1].split("data: ", 1)[1]) == {
        "code": 504,
        "message": "LLM request timed out",
    }

    assert "event: done" not in response.text
