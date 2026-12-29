import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.redis_client import create_redis_client
from app.exception_handlers import register_exception_handlers
from app.llm.client import LLMClient
from app.middleware import register_middleware
from app.routers.chat import router as chat_router
from app.routers.conversations import router as conversations_router
from app.routers.health import router as health_router
from app.routers.users import router as users_router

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
        llm_client = LLMClient(settings.get_llm_config())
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

register_exception_handlers(app)

app.include_router(health_router, tags=["Health"])
app.include_router(
    users_router,
    prefix="/users",
    tags=["Users"],
)
app.include_router(chat_router, prefix="/chat", tags=["Chat"])
app.include_router(
    conversations_router, prefix="/conversations", tags=["Conversations"]
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static",
)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


register_middleware(app)
