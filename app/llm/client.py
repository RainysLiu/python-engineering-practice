from openai import OpenAI
from pydantic import BaseModel

from app.config import Settings


class LLMResponse(BaseModel):
    content: str
    model: str
    total_tokens: int | None = None


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

        self._client = OpenAI(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=str(settings.llm_base_url),
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
        )

    def chat(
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
            raise RuntimeError("LLM returned empty content")

        return LLMResponse(
            content=content,
            model=self._settings.llm_model,
            total_tokens=total_tokens,
        )

    def close(self) -> None:
        self._client.close()
