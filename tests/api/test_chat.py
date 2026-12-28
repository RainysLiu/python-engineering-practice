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
        message="Hello",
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
        message="Hello",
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
        message="Hello",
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
    llm_mock.chat.assert_called_once_with(message="Hello", temperature=None)
