from fastapi import APIRouter

from app.dependencies import ChatServiceDep
from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter()


@router.post("", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    chat_service: ChatServiceDep,
) -> ChatResponse:
    return chat_service.chat(request)
