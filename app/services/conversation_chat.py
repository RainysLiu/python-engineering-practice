import logging
import time
from collections.abc import Generator
from contextlib import closing
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.exceptions import (
    ConversationBusyError,
    ConversationNotFoundError,
    MessageStateConflictError,
)
from app.llm.client import LLMClient
from app.llm.context import build_context
from app.llm.schemas import LLMMessage
from app.repositories import conversation as conversation_repository
from app.repositories import message as message_repository
from app.repositories.message import FinalMessageStatus
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatStreamCancelled,
    ChatStreamDone,
    ChatStreamEvent,
    ChatStreamMessage,
)

logger = logging.getLogger(__name__)

CANCELLATION_CHECK_INTERVAL = 0.5

HEARTBEAT_INTERVAL = 10.0

GENERATION_TIMEOUT = 120


@dataclass(frozen=True)
class PreparedChat:
    conversation_id: int
    assistant_message_id: int
    messages: list[LLMMessage]


class ConversationChatService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        llm_client: LLMClient,
    ) -> None:
        self._session_factory = session_factory
        self._llm_client = llm_client

    def _prepare_chat(
        self,
        conversation_id: int,
        user_id: int,
        message: str,
    ) -> PreparedChat:
        with self._session_factory.begin() as db:
            conversation = conversation_repository.get_conversation_by_id(
                db=db,
                conversation_id=conversation_id,
                user_id=user_id,
            )

            if conversation is None:
                raise ConversationNotFoundError(conversation_id)

            recovered_count = message_repository.recover_stale_messages(
                db=db,
                conversation_id=conversation_id,
                timeout_seconds=GENERATION_TIMEOUT,
            )

            if recovered_count:
                logger.warning(
                    "Recovering stale messages: " "conversation_id=%s, count=%s",
                    conversation_id,
                    recovered_count,
                )

            history = message_repository.list_messages(
                db=db,
                conversation_id=conversation_id,
            )

            messages = build_context(
                history=history,
                current_message=message,
            )

            message_repository.create_message(
                db=db,
                conversation_id=conversation_id,
                role="user",
                content=message,
                status="completed",
            )

            try:
                assistant_message = message_repository.create_message(
                    db=db,
                    conversation_id=conversation_id,
                    role="assistant",
                    content="",
                    status="generating",
                    model=self._llm_client.model,
                )
            except IntegrityError as exc:
                diag = getattr(exc.orig, "diag", None)
                constraint_name = getattr(diag, "constraint_name", None)

                if constraint_name == "uq_messages_generating_assistant":
                    raise ConversationBusyError(conversation_id) from exc

                raise

            conversation_repository.update_conversation_time(
                db=db,
                conversation=conversation,
            )

            return PreparedChat(
                conversation_id=conversation_id,
                assistant_message_id=assistant_message.id,
                messages=messages,
            )

    def _finish_chat(
        self,
        prepared: PreparedChat,
        user_id: int,
        content: str,
        status: FinalMessageStatus,
        total_tokens: int | None = None,
    ) -> bool:
        with self._session_factory.begin() as db:
            conversation = conversation_repository.get_conversation_by_id(
                db=db,
                conversation_id=prepared.conversation_id,
                user_id=user_id,
            )

            if conversation is None:
                raise ConversationNotFoundError(prepared.conversation_id)

            updated = message_repository.finalize_assistant_message(
                db=db,
                conversation_id=prepared.conversation_id,
                message_id=prepared.assistant_message_id,
                content=content,
                status=status,
                total_tokens=total_tokens,
            )

            if updated:
                conversation_repository.update_conversation_time(
                    db=db,
                    conversation=conversation,
                )

            return updated

    def _mark_failed(
        self,
        prepared: PreparedChat,
        user_id: int,
        content: str = "",
    ) -> None:
        try:
            updated = self._finish_chat(
                prepared=prepared,
                user_id=user_id,
                content=content,
                status="failed",
            )

            if not updated:
                logger.warning(
                    "Message could not be marked failed: " "message_id=%s",
                    prepared.assistant_message_id,
                )

        except Exception:
            logger.exception(
                "Failed to persist message failure state: " "message_id=%s",
                prepared.assistant_message_id,
            )

    def chat(
        self,
        conversation_id: int,
        user_id: int,
        request: ChatRequest,
    ) -> ChatResponse:
        prepared = self._prepare_chat(
            conversation_id=conversation_id,
            user_id=user_id,
            message=request.message,
        )

        try:
            result = self._llm_client.chat(
                messages=prepared.messages,
                temperature=request.temperature,
            )

        except Exception:
            self._mark_failed(
                prepared=prepared,
                user_id=user_id,
            )
            raise

        try:
            updated = self._finish_chat(
                prepared=prepared,
                user_id=user_id,
                content=result.content,
                status="completed",
                total_tokens=result.total_tokens,
            )

        except ConversationNotFoundError:
            raise

        except Exception:
            self._mark_failed(
                prepared=prepared,
                user_id=user_id,
                content=result.content,
            )
            raise

        if not updated:
            if self._is_cancellation_requested(prepared):
                self._finish_chat(
                    prepared=prepared,
                    user_id=user_id,
                    content=result.content,
                    status="cancelled",
                )

            raise MessageStateConflictError(prepared.assistant_message_id)

        return ChatResponse(
            answer=result.content,
            model=result.model,
            usage=result.total_tokens,
        )

    def _mark_cancelled(
        self,
        prepared: PreparedChat,
        user_id: int,
        content: str,
    ) -> None:
        try:
            updated = self._finish_chat(
                prepared=prepared,
                user_id=user_id,
                content=content,
                status="cancelled",
            )

            if not updated:
                logger.warning(
                    "Message could not be marked cancelled: " "message_id=%s",
                    prepared.assistant_message_id,
                )

        except Exception:
            logger.exception(
                "Failed to persist cancelled message: " "message_id=%s",
                prepared.assistant_message_id,
            )

    def stream_chat(
        self,
        conversation_id: int,
        user_id: int,
        request: ChatRequest,
    ) -> tuple[int, Generator[ChatStreamEvent, None, None]]:
        prepared = self._prepare_chat(
            conversation_id=conversation_id,
            user_id=user_id,
            message=request.message,
        )

        return (
            prepared.assistant_message_id,
            self._generate_stream(
                prepared=prepared,
                user_id=user_id,
                request=request,
            ),
        )

    def _generate_stream(
        self,
        prepared: PreparedChat,
        user_id: int,
        request: ChatRequest,
    ) -> Generator[ChatStreamEvent, None, None]:
        content_parts: list[str] = []
        total_tokens: int | None = None

        last_check = time.monotonic()
        last_heartbeat = last_check
        cancelled = False

        try:
            with closing(
                self._llm_client.stream_chat(
                    messages=prepared.messages,
                    temperature=request.temperature,
                )
            ) as stream:
                for chunk in stream:
                    now = time.monotonic()

                    if now - last_check >= CANCELLATION_CHECK_INTERVAL:
                        last_check = now

                        if self._is_cancellation_requested(prepared):
                            cancelled = True
                            break

                    if now - last_heartbeat >= HEARTBEAT_INTERVAL:
                        last_heartbeat = now

                        updated = self._update_heartbeat(prepared)

                        if not updated:
                            if self._is_cancellation_requested(prepared):
                                cancelled = True
                                break

                            raise MessageStateConflictError(
                                prepared.assistant_message_id
                            )

                    if chunk.total_tokens is not None:
                        total_tokens = chunk.total_tokens

                    if chunk.content:
                        content_parts.append(chunk.content)

                        yield ChatStreamMessage(
                            content=chunk.content,
                        )

        except GeneratorExit:
            self._mark_cancelled(
                prepared=prepared,
                user_id=user_id,
                content="".join(content_parts),
            )
            raise

        except MessageStateConflictError:
            raise

        except Exception:
            self._mark_failed(
                prepared=prepared,
                user_id=user_id,
                content="".join(content_parts),
            )
            raise

        content = "".join(content_parts)

        if cancelled:
            updated = self._finish_chat(
                prepared=prepared,
                user_id=user_id,
                content=content,
                status="cancelled",
            )

            if not updated:
                raise MessageStateConflictError(prepared.assistant_message_id)

            yield ChatStreamCancelled(
                message_id=prepared.assistant_message_id,
            )

            return

        try:
            updated = self._finish_chat(
                prepared=prepared,
                user_id=user_id,
                content=content,
                status="completed",
                total_tokens=total_tokens,
            )

        except ConversationNotFoundError:
            raise

        except Exception:
            self._mark_failed(
                prepared=prepared,
                user_id=user_id,
                content=content,
            )
            raise

        if not updated:
            if self._is_cancellation_requested(prepared):
                cancelled_updated = self._finish_chat(
                    prepared=prepared,
                    user_id=user_id,
                    content=content,
                    status="cancelled",
                )

                if cancelled_updated:
                    yield ChatStreamCancelled(
                        message_id=prepared.assistant_message_id,
                    )
                    return

            raise MessageStateConflictError(prepared.assistant_message_id)

        yield ChatStreamDone(
            model=self._llm_client.model,
            usage=total_tokens,
        )

    def cancel_message(
        self,
        conversation_id: int,
        message_id: int,
        user_id: int,
    ) -> None:
        with self._session_factory.begin() as db:
            conversation = conversation_repository.get_conversation_by_id(
                db=db,
                conversation_id=conversation_id,
                user_id=user_id,
            )

            if conversation is None:
                raise ConversationNotFoundError(conversation_id)

            updated = message_repository.request_message_cancellation(
                db=db,
                conversation_id=conversation_id,
                message_id=message_id,
            )

            if updated:
                return

            if message_repository.is_cancellation_requested(
                db=db,
                conversation_id=conversation_id,
                message_id=message_id,
            ):
                return

            raise MessageStateConflictError(message_id)

    def _is_cancellation_requested(
        self,
        prepared: PreparedChat,
    ) -> bool:
        with self._session_factory() as db:
            return message_repository.is_cancellation_requested(
                db=db,
                conversation_id=prepared.conversation_id,
                message_id=prepared.assistant_message_id,
            )

    def _update_heartbeat(
        self,
        prepared: PreparedChat,
    ) -> bool:
        with self._session_factory.begin() as db:
            return message_repository.update_message_heartbeat(
                db=db,
                conversation_id=prepared.conversation_id,
                message_id=prepared.assistant_message_id,
            )
