import logging
import time
import uuid

from fastapi import FastAPI, Request
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

logger = logging.getLogger("app.main")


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


def register_middleware(app: FastAPI) -> None:
    app.middleware("http")(add_process_time_header)
