from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import StreamingResponse

from app.dependencies import (
    ConversationChatServiceDep,
    ConversationServiceDep,
    CurrentUserIdDep,
)
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.chat import ChatCancellationResponse, ChatRequest, ChatResponse
from app.schemas.conversation import (
    ConversationCreate,
    ConversationResponse,
    MessageResponse,
)
from app.sse import generate_sse

router = APIRouter()


@router.post(
    "/",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    request: ConversationCreate,
    service: ConversationServiceDep,
    user_id: CurrentUserIdDep,
) -> Conversation:
    return service.create_conversation(
        user_id=user_id,
        title=request.title,
    )


@router.get(
    "/",
    response_model=list[ConversationResponse],
)
def list_conversations(
    service: ConversationServiceDep,
    user_id: CurrentUserIdDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[Conversation]:
    return service.list_conversations(
        user_id=user_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
)
def get_conversation(
    conversation_id: int,
    service: ConversationServiceDep,
    user_id: CurrentUserIdDep,
) -> Conversation:
    return service.get_conversation(
        conversation_id=conversation_id,
        user_id=user_id,
    )


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(
    conversation_id: int,
    service: ConversationServiceDep,
    user_id: CurrentUserIdDep,
) -> Response:
    service.delete_conversation(
        conversation_id=conversation_id,
        user_id=user_id,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
def list_messages(
    conversation_id: int,
    service: ConversationServiceDep,
    user_id: CurrentUserIdDep,
) -> list[Message]:
    return service.list_messages(
        conversation_id=conversation_id,
        user_id=user_id,
    )


@router.post(
    "/{conversation_id}/chat",
    response_model=ChatResponse,
)
def chat(
    conversation_id: int,
    request: ChatRequest,
    service: ConversationChatServiceDep,
    user_id: CurrentUserIdDep,
) -> ChatResponse:
    return service.chat(
        conversation_id=conversation_id,
        user_id=user_id,
        request=request,
    )


@router.post(
    "/{conversation_id}/chat/stream",
    response_class=StreamingResponse,
)
def stream_chat(
    conversation_id: int,
    request: ChatRequest,
    service: ConversationChatServiceDep,
    user_id: CurrentUserIdDep,
) -> StreamingResponse:
    assistant_message_id, events = service.stream_chat(
        conversation_id=conversation_id,
        user_id=user_id,
        request=request,
    )

    return StreamingResponse(
        generate_sse(events),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Assistant-Message-ID": str(assistant_message_id),
        },
    )


@router.post(
    "/{conversation_id}/messages/{message_id}/cancel",
    response_model=ChatCancellationResponse,
    status_code=202,
)
def cancel_message(
    conversation_id: int,
    message_id: int,
    user_id: CurrentUserIdDep,
    service: ConversationChatServiceDep,
) -> ChatCancellationResponse:
    service.cancel_message(
        conversation_id=conversation_id,
        message_id=message_id,
        user_id=user_id,
    )

    return ChatCancellationResponse(
        message_id=message_id,
    )
