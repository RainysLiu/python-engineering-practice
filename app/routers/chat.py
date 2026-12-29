from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.dependencies import ChatServiceDep
from app.schemas.chat import ChatRequest, ChatResponse
from app.sse import generate_sse

router = APIRouter()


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
    events = chat_service.stream_chat(request)

    return StreamingResponse(
        generate_sse(events),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
