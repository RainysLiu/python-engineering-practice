import logging
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.dependencies import CurrentUser, RedisClient, get_current_user, require_admin
from app.exceptions import UserNotFoundError
from app.redis_client import create_redis_client
from app.routers.users import router as users_router
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.user import UserAlreadyExistsError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    redis_client = create_redis_client()
    app.state.redis = redis_client

    logger.info("Redis client initialized")

    try:
        yield
    finally:
        redis_client.close()
        logger.info("Redis client closed")


app = FastAPI(title="Python Engineering Practice", version="1.0.0", lifespan=lifespan)

app.include_router(
    users_router,
    prefix="/users",
    tags=["Users"],
)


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


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    return ChatResponse(
        answer=f"You said: {request.message}",
        model=request.model,
        usage=10,
    )


@app.get("/profile")
def get_profile(
    current_user: Annotated[
        CurrentUser,
        Depends(get_current_user),
    ],
) -> dict[str, CurrentUser]:
    return {
        "user": current_user,
    }


@app.get("/admin")
def get_admin(
    current_user: Annotated[
        CurrentUser,
        Depends(require_admin),
    ],
) -> dict[str, CurrentUser]:
    return {"user": current_user}


@app.get("/redis-check")
def redis_check(redis_client: RedisClient) -> dict[str, str]:
    redis_client.ping()

    return {"status": "ok"}
