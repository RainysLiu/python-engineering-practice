from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.dependencies import (
    ConversationServiceDep,
    CurrentUserIdDep,
)
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.conversation import (
    ConversationCreate,
    ConversationResponse,
    MessageResponse,
)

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
