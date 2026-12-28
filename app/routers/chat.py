from collections.abc import Iterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.dependencies import ChatServiceDep
from app.exception_handlers import LLM_ERROR_MAPPING
from app.llm.exceptions import LLMError
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatStreamError,
    SSEEvent,
)
from app.services.chat import ChatService

router = APIRouter()


def format_sse(event: SSEEvent) -> str:
    data = event.model_dump_json(exclude={"event"})

    return f"event: {event.event}\ndata: {data}\n\n"


def generate_sse(
    request: ChatRequest,
    chat_service: ChatService,
) -> Iterator[str]:
    try:
        for event in chat_service.stream_chat(request):
            yield format_sse(event)

    except LLMError as exc:
        status_code, message = LLM_ERROR_MAPPING.get(
            type(exc),
            LLM_ERROR_MAPPING[LLMError],
        )

        yield format_sse(
            ChatStreamError(
                code=status_code,
                message=message,
            )
        )


@router.post("", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    chat_service: ChatServiceDep,
) -> ChatResponse:
    return chat_service.chat(request)


@router.post("/stream", response_class=StreamingResponse)
def stream_chat(
    request: ChatRequest,
    chat_service: ChatServiceDep,
) -> StreamingResponse:
    return StreamingResponse(
        generate_sse(request, chat_service),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
