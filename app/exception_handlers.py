import logging
from typing import Final

from fastapi import Request, status
from fastapi.responses import JSONResponse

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
