from typing import Annotated, cast

from fastapi import Depends, HTTPException, Request, status
from redis import Redis
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.llm.client import LLMClient
from app.services.chat import ChatService
from app.services.conversation import ConversationService
from app.services.conversation_chat import ConversationChatService

DBSessionDep = Annotated[Session, Depends(get_db)]


def get_redis(request: Request) -> Redis:
    return cast(Redis, request.app.state.redis)


RedisClientDep = Annotated[Redis, Depends(get_redis)]


def get_llm_client(request: Request) -> LLMClient:
    return cast(LLMClient, request.app.state.llm_client)


LLMClientDep = Annotated[LLMClient, Depends(get_llm_client)]


def get_chat_service(llm_client: LLMClientDep) -> ChatService:
    return ChatService(llm_client)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]


def get_conversation_service(
    db: DBSessionDep,
) -> ConversationService:
    return ConversationService(db)


ConversationServiceDep = Annotated[
    ConversationService,
    Depends(get_conversation_service),
]


def get_current_user_id() -> int:
    settings = get_settings()

    if settings.dev_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Development user is not configured",
        )

    return settings.dev_user_id


CurrentUserIdDep = Annotated[
    int,
    Depends(get_current_user_id),
]


def get_session_factory() -> sessionmaker[Session]:
    return SessionLocal


SessionFactoryDep = Annotated[
    sessionmaker[Session],
    Depends(get_session_factory),
]


def get_conversation_chat_service(
    session_factory: SessionFactoryDep,
    llm_client: LLMClientDep,
) -> ConversationChatService:
    return ConversationChatService(
        session_factory=session_factory,
        llm_client=llm_client,
    )


ConversationChatServiceDep = Annotated[
    ConversationChatService,
    Depends(get_conversation_chat_service),
]
