from collections.abc import Generator

from app.llm.client import LLMClient
from app.llm.schemas import LLMMessage
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatStreamDone,
    ChatStreamEvent,
    ChatStreamMessage,
)


class ChatService:
    def __init__(self, llm_client: LLMClient) -> None:
        self._llm_client = llm_client

    def chat(self, request: ChatRequest) -> ChatResponse:
        result = self._llm_client.chat(
            messages=[LLMMessage(role="user", content=request.message)],
            temperature=request.temperature,
        )

        return ChatResponse(
            answer=result.content,
            model=result.model,
            usage=result.total_tokens,
        )

    def stream_chat(
        self,
        request: ChatRequest,
    ) -> Generator[ChatStreamEvent, None, None]:
        total_tokens: int | None = None

        for chunk in self._llm_client.stream_chat(
            messages=[LLMMessage(role="user", content=request.message)],
            temperature=request.temperature,
        ):
            if chunk.total_tokens is not None:
                total_tokens = chunk.total_tokens

            if chunk.content:
                yield ChatStreamMessage(
                    content=chunk.content,
                )

        yield ChatStreamDone(
            model=self._llm_client.model,
            usage=total_tokens,
        )
