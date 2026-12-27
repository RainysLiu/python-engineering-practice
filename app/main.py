import logging
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.config import get_settings
from app.exception_handlers import llm_exception_handler
from app.exceptions import UserNotFoundError
from app.llm.client import LLMClient
from app.llm.exceptions import LLMError
from app.redis_client import create_redis_client
from app.routers.chat import router as chat_router
from app.routers.health import router as health_router
from app.routers.users import router as users_router
from app.services.user import UserAlreadyExistsError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = get_settings()

    redis_client = create_redis_client()
    try:
        llm_client = LLMClient(settings)
        try:
            app.state.redis = redis_client
            app.state.llm_client = llm_client

            logger.info("Redis client initialized")
            logger.info("LLM client initialized")

            yield

        finally:
            llm_client.close()
            logger.info("LLM client closed")
    finally:
        redis_client.close()
        logger.info("Redis client closed")


app = FastAPI(title="Python Engineering Practice", version="1.0.0", lifespan=lifespan)

app.add_exception_handler(
    LLMError,
    llm_exception_handler,
)

app.include_router(health_router, tags=["Health"])
app.include_router(
    users_router,
    prefix="/users",
    tags=["Users"],
)
app.include_router(chat_router, prefix="/chat", tags=["Chat"])


@app.middleware("http")
async def add_process_time_header(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id

    start_time = time.perf_counter()

    response = await call_next(request)

    process_time = time.perf_counter() - start_time

    response.headers["X-Process-Time"] = str(process_time)
    response.headers["X-Request-ID"] = request_id

    logger.info(
        "Request completed: method=%s path=%s status_code=%s "
        "request_id=%s process_time=%.4fs",
        request.method,
        request.url.path,
        response.status_code,
        request_id,
        process_time,
    )

    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code,
            "message": str(exc.detail),
            "path": request.url.path,
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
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


@app.exception_handler(Exception)
async def global_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception(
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


@app.exception_handler(UserNotFoundError)
async def user_not_found_handler(
    request: Request,
    exc: UserNotFoundError,
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={
            "code": 404,
            "message": str(exc),
            "path": request.url.path,
        },
    )


@app.exception_handler(UserAlreadyExistsError)
async def user_exists_handler(
    request: Request,
    exc: UserAlreadyExistsError,
) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "code": 409,
            "message": str(exc),
            "path": request.url.path,
        },
    )
