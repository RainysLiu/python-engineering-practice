from app.llm.client import LLMClient
from app.schemas.chat import ChatRequest, ChatResponse


class ChatService:
    def __init__(self, llm_client: LLMClient) -> None:
        self._llm_client = llm_client

    def chat(self, request: ChatRequest) -> ChatResponse:
        result = self._llm_client.chat(
            message=request.message,
            temperature=request.temperature,
        )

        return ChatResponse(
            answer=result.content,
            model=result.model,
            usage=result.total_tokens,
        )
