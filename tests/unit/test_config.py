import os
from collections.abc import Generator
from unittest.mock import patch

import pytest
from pydantic import HttpUrl, SecretStr, ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def clean_environment() -> Generator[None, None, None]:
    with patch.dict(os.environ, {}, clear=True):
        yield


def test_ollama_default_config() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="ollama",
    )

    config = settings.get_llm_config()

    assert config.llm_model == "qwen2.5:1.5b"
    assert str(config.llm_base_url) == "http://localhost:11434/v1"
    assert config.llm_api_key.get_secret_value() == "ollama"
    assert config.llm_timeout == 120.0
    assert config.llm_max_retries == 0
    assert config.llm_temperature == 0.7


def test_ollama_custom_config() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        ollama_model="custom-model",
        ollama_timeout=180.0,
        ollama_max_retries=1,
        llm_temperature=0.0,
    )

    config = settings.get_llm_config()

    assert config.llm_model == "custom-model"
    assert config.llm_timeout == 180.0
    assert config.llm_max_retries == 1
    assert config.llm_temperature == 0.0


def test_dashscope_config() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="dashscope",
        dashscope_api_key=SecretStr("fake-api-key"),
        dashscope_base_url=HttpUrl("https://example.com/v1"),
    )

    config = settings.get_llm_config()

    assert config.llm_model == "qwen4-max"
    assert str(config.llm_base_url) == "https://example.com/v1"
    assert config.llm_api_key.get_secret_value() == "fake-api-key"
    assert config.llm_timeout == 60.0
    assert config.llm_max_retries == 2


def test_dashscope_missing_api_key() -> None:
    with pytest.raises(ValidationError, match="DASHSCOPE_API_KEY"):
        Settings(
            _env_file=None,
            llm_provider="dashscope",
            dashscope_base_url=HttpUrl("https://example.com/v1"),
        )


def test_dashscope_missing_base_url() -> None:
    with pytest.raises(ValidationError, match="DASHSCOPE_BASE_URL"):
        Settings(
            _env_file=None,
            llm_provider="dashscope",
            dashscope_api_key=SecretStr("fake-api-key"),
        )


def test_invalid_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "invalid")

    with pytest.raises(ValidationError, match="llm_provider"):
        Settings(_env_file=None)


@pytest.mark.parametrize("temperature", [-0.1, 2.0])
def test_invalid_temperature(temperature: float) -> None:
    with pytest.raises(ValidationError, match="llm_temperature"):
        Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_temperature=temperature,
        )
