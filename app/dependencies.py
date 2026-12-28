from typing import Annotated, cast

from fastapi import Depends, Request
from redis import Redis
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.llm.client import LLMClient
from app.services.chat import ChatService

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
