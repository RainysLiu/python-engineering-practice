import logging
from collections.abc import Generator
from contextlib import closing

from app.exception_handlers import LLM_ERROR_MAPPING
from app.exceptions import (
    ConversationNotFoundError,
    MessageStateConflictError,
)
from app.llm.exceptions import LLMError
from app.schemas.chat import (
    ChatStreamError,
    ChatStreamEvent,
    SSEEvent,
)

logger = logging.getLogger(__name__)


def format_sse(event: SSEEvent) -> str:
    data = event.model_dump_json(exclude={"event"})

    return f"event: {event.event}\ndata: {data}\n\n"


def generate_sse(
    events: Generator[ChatStreamEvent, None, None],
) -> Generator[str, None, None]:
    try:
        with closing(events):
            for event in events:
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

    except MessageStateConflictError as exc:
        yield format_sse(
            ChatStreamError(
                code=409,
                message=str(exc),
            )
        )

    except ConversationNotFoundError as exc:
        yield format_sse(
            ChatStreamError(
                code=404,
                message=str(exc),
            )
        )

    except Exception:
        logger.exception("Unexpected streaming error")

        yield format_sse(
            ChatStreamError(
                code=500,
                message="Internal server error",
            )
        )
