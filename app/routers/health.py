from fastapi import APIRouter

from app.dependencies import RedisClientDep

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/redis-check")
def redis_check(redis_client: RedisClientDep) -> dict[str, str]:
    redis_client.ping()

    return {"status": "ok"}
