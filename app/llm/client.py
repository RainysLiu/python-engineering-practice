from collections.abc import Generator, Iterator

import httpx2
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)
from openai.types.chat import ChatCompletionMessageParam

from app.core.config import LLMConfig
from app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)
from app.llm.schemas import LLMMessage, LLMResponse, LLMStreamChunk


class LLMClient:
    def __init__(self, settings: LLMConfig) -> None:
        self._settings = settings

        self._client = OpenAI(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=str(settings.llm_base_url),
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
        )

    @property
    def model(self) -> str:
        return self._settings.llm_model

    @staticmethod
    def _to_openai_messages(
        messages: list[LLMMessage],
    ) -> list[ChatCompletionMessageParam]:
        result: list[ChatCompletionMessageParam] = []

        for message in messages:
            if message.role == "system":
                result.append(
                    {
                        "role": "system",
                        "content": message.content,
                    }
                )

            elif message.role == "user":
                result.append(
                    {
                        "role": "user",
                        "content": message.content,
                    }
                )

            else:
                result.append(
                    {
                        "role": "assistant",
                        "content": message.content,
                    }
                )

        return result

    def _stream_chat(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
    ) -> Iterator[LLMStreamChunk]:
        response = self._client.chat.completions.create(
            model=self._settings.llm_model,
            messages=self._to_openai_messages(messages),
            temperature=(
                temperature
                if temperature is not None
                else self._settings.llm_temperature
            ),
            stream=True,
            stream_options={"include_usage": True},
        )

        has_content = False

        with response:
            for chunk in response:
                if chunk.usage is not None:
                    yield LLMStreamChunk(
                        total_tokens=chunk.usage.total_tokens,
                    )

                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta

                if delta.content:
                    has_content = True

                    yield LLMStreamChunk(
                        content=delta.content,
                    )

        if not has_content:
            raise LLMResponseError("LLM returned empty content")

    def stream_chat(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
    ) -> Generator[LLMStreamChunk]:
        try:
            yield from self._stream_chat(
                messages=messages,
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

    def chat(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
    ) -> LLMResponse:
        content_parts: list[str] = []
        total_tokens: int | None = None

        for chunk in self.stream_chat(
            messages=messages,
            temperature=temperature,
        ):
            if chunk.content:
                content_parts.append(chunk.content)

            if chunk.total_tokens is not None:
                total_tokens = chunk.total_tokens

        return LLMResponse(
            content="".join(content_parts),
            model=self._settings.llm_model,
            total_tokens=total_tokens,
        )

    def close(self) -> None:
        self._client.close()
