from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import (
    BaseModel,
    Field,
    HttpUrl,
    SecretStr,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class LLMConfig(BaseModel):
    llm_api_key: SecretStr = Field(min_length=1)
    llm_base_url: HttpUrl
    llm_model: str = Field(min_length=1)
    llm_timeout: float = Field(gt=0)
    llm_max_retries: int = Field(ge=0)
    llm_temperature: float = Field(ge=0, lt=2)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # Common configuration
    llm_provider: Literal["ollama", "dashscope"]
    llm_temperature: float = Field(default=0.7, ge=0, lt=2)

    # DashScope configuration
    dashscope_api_key: SecretStr | None = Field(default=None, min_length=1)
    dashscope_base_url: HttpUrl | None = None
    dashscope_model: str = Field(default="qwen4-max", min_length=1)
    dashscope_timeout: float = Field(default=60.0, gt=0)
    dashscope_max_retries: int = Field(default=2, ge=0)

    # Ollama configuration
    ollama_base_url: HttpUrl = HttpUrl("http://localhost:11434/v1")
    ollama_model: str = Field(default="qwen2.5:1.5b", min_length=1)
    ollama_timeout: float = Field(default=120.0, gt=0)
    ollama_max_retries: int = Field(default=0, ge=0)

    dev_user_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_provider(self) -> Self:
        if self.llm_provider == "dashscope":
            if self.dashscope_api_key is None:
                raise ValueError("DASHSCOPE_API_KEY is required")

            if self.dashscope_base_url is None:
                raise ValueError("DASHSCOPE_BASE_URL is required")

        return self

    def get_llm_config(self) -> LLMConfig:
        if self.llm_provider == "ollama":
            return LLMConfig(
                llm_api_key=SecretStr("ollama"),
                llm_base_url=self.ollama_base_url,
                llm_model=self.ollama_model,
                llm_timeout=self.ollama_timeout,
                llm_max_retries=self.ollama_max_retries,
                llm_temperature=self.llm_temperature,
            )

        if self.dashscope_api_key is None or self.dashscope_base_url is None:
            raise ValueError("DashScope configuration is incomplete")

        return LLMConfig(
            llm_api_key=self.dashscope_api_key,
            llm_base_url=self.dashscope_base_url,
            llm_model=self.dashscope_model,
            llm_timeout=self.dashscope_timeout,
            llm_max_retries=self.dashscope_max_retries,
            llm_temperature=self.llm_temperature,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
