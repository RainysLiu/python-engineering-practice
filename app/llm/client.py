import httpx2
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)
from pydantic import BaseModel

from app.core.config import LLMConfig
from app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)


class LLMResponse(BaseModel):
    content: str
    model: str
    total_tokens: int | None = None


class LLMClient:
    def __init__(self, settings: LLMConfig) -> None:
        self._settings = settings

        self._client = OpenAI(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=str(settings.llm_base_url),
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
        )

    def _chat(
        self,
        message: str,
        temperature: float | None = None,
    ) -> LLMResponse:
        response = self._client.chat.completions.create(
            model=self._settings.llm_model,
            messages=[
                {
                    "role": "user",
                    "content": message,
                }
            ],
            temperature=(
                temperature
                if temperature is not None
                else self._settings.llm_temperature
            ),
            stream=True,
            stream_options={"include_usage": True},
        )

        content_parts: list[str] = []
        total_tokens: int | None = None

        with response:
            for chunk in response:
                if chunk.usage is not None:
                    total_tokens = chunk.usage.total_tokens

                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta

                if delta.content:
                    content_parts.append(delta.content)

        content = "".join(content_parts)

        if not content:
            raise LLMResponseError("LLM returned empty content")

        return LLMResponse(
            content=content,
            model=self._settings.llm_model,
            total_tokens=total_tokens,
        )

    def close(self) -> None:
        self._client.close()

    def chat(
        self,
        message: str,
        temperature: float | None = None,
    ) -> LLMResponse:
        try:
            return self._chat(
                message=message,
                temperature=temperature,
            )

        except (APITimeoutError, httpx2.TimeoutException) as exc:
            raise LLMTimeoutError("LLM request timed out") from exc

        except (APIConnectionError, httpx2.TransportError) as exc:
            raise LLMConnectionError("Failed to connect to LLM service") from exc

        except RateLimitError as exc:
            raise LLMRateLimitError("LLM provider rate limit exceeded") from exc

        except AuthenticationError as exc:
            raise LLMAuthenticationError("LLM provider authentication failed") from exc

        except APIError as exc:
            raise LLMError("LLM provider request failed") from exc
