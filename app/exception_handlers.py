import logging
from typing import Final

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions import (
    ConversationBusyError,
    ConversationNotFoundError,
    MessageStateConflictError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from app.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)


LLM_ERROR_MAPPING: Final[dict[type[LLMError], tuple[int, str]]] = {
    LLMTimeoutError: (
        status.HTTP_504_GATEWAY_TIMEOUT,
        "LLM request timed out",
    ),
    LLMConnectionError: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "LLM service unavailable",
    ),
    LLMRateLimitError: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "LLM service temporarily busy",
    ),
    LLMAuthenticationError: (
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "LLM service configuration error",
    ),
    LLMResponseError: (
        status.HTTP_502_BAD_GATEWAY,
        "Invalid response from LLM service",
    ),
    LLMError: (
        status.HTTP_502_BAD_GATEWAY,
        "LLM provider request failed",
    ),
}


async def llm_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, LLMError):
        raise exc

    status_code, message = LLM_ERROR_MAPPING.get(
        type(exc),
        LLM_ERROR_MAPPING[LLMError],
    )

    logger.warning(
        "LLM request failed: error_type=%s path=%s request_id=%s",
        type(exc).__name__,
        request.url.path,
        getattr(request.state, "request_id", None),
    )

    return JSONResponse(
        status_code=status_code,
        content={
            "code": status_code,
            "message": message,
            "path": request.url.path,
        },
    )


main_logger = logging.getLogger("app.main")


async def http_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise exc

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code,
            "message": str(exc.detail),
            "path": request.url.path,
        },
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc

    return JSONResponse(
        status_code=422,
        content={
            "code": 422,
            "message": "Request validation failed",
            "errors": [
                {
                    "loc": error["loc"],
                    "msg": error["msg"],
                    "type": error["type"],
                }
                for error in exc.errors()
            ],
            "path": request.url.path,
        },
    )


async def global_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    main_logger.exception(
        "Unhandled exception: %s %s request_id=%s",
        request.method,
        request.url.path,
        getattr(request.state, "request_id", None),
    )

    return JSONResponse(
        status_code=500,
        content={
            "code": 500,
            "message": "Internal server error",
            "path": request.url.path,
        },
    )


async def user_not_found_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, UserNotFoundError):
        raise exc

    return JSONResponse(
        status_code=404,
        content={
            "code": 404,
            "message": str(exc),
            "path": request.url.path,
        },
    )


async def user_exists_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, UserAlreadyExistsError):
        raise exc

    return JSONResponse(
        status_code=409,
        content={
            "code": 409,
            "message": str(exc),
            "path": request.url.path,
        },
    )


async def conversation_not_found_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, ConversationNotFoundError):
        raise exc

    return JSONResponse(
        status_code=404,
        content={
            "code": 404,
            "message": str(exc),
            "path": request.url.path,
        },
    )


async def message_state_conflict_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, MessageStateConflictError):
        raise exc

    return JSONResponse(
        status_code=409,
        content={
            "code": 409,
            "message": str(exc),
            "path": request.url.path,
        },
    )


async def conversation_busy_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, ConversationBusyError):
        raise exc

    return JSONResponse(
        status_code=409,
        content={
            "code": 409,
            "message": str(exc),
            "path": request.url.path,
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LLMError, llm_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, global_exception_handler)
    app.add_exception_handler(UserNotFoundError, user_not_found_handler)
    app.add_exception_handler(UserAlreadyExistsError, user_exists_handler)
    app.add_exception_handler(
        ConversationNotFoundError,
        conversation_not_found_handler,
    )
    app.add_exception_handler(MessageStateConflictError, message_state_conflict_handler)
    app.add_exception_handler(ConversationBusyError, conversation_busy_handler)
