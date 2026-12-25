import logging
import random
from enum import Enum
from typing import cast

from pydantic import ValidationError
from redis import Redis, RedisError

from app.schemas.user import UserResponse

logger = logging.getLogger(__name__)

USER_CACHE_TTL = 300
USER_CACHE_TTL_JITTER = 60
USER_NOT_FOUND_TTL = 60


class CacheStatus(Enum):
    NOT_FOUND = "__NOT_FOUND__"


def _get_user_cache_key(user_id: int) -> str:
    return f"user:{user_id}"


def get_user_cache(
    redis_client: Redis,
    user_id: int,
) -> UserResponse | CacheStatus | None:
    key = _get_user_cache_key(user_id)

    try:

        cached_user = cast(str | None, redis_client.get(key))

        if cached_user is None:
            return None

        if cached_user == CacheStatus.NOT_FOUND.value:
            return CacheStatus.NOT_FOUND

        return UserResponse.model_validate_json(cached_user)
    except RedisError:
        logger.warning(
            "Failed to read user cache: user_id=%s",
            user_id,
            exc_info=True,
        )
        return None
    except ValidationError:
        logger.warning(
            "Invalid user cache data: user_id=%s",
            user_id,
            exc_info=True,
        )
        return None


def set_user_cache(
    redis_client: Redis,
    user: UserResponse,
) -> None:
    key = _get_user_cache_key(user.id)

    ttl = USER_CACHE_TTL + random.randint(0, USER_CACHE_TTL_JITTER)

    try:
        redis_client.set(
            key,
            user.model_dump_json(),
            ex=ttl,
        )
    except RedisError:
        logger.warning(
            "Failed to write user cache: user_id=%s",
            user.id,
            exc_info=True,
        )


def delete_user_cache(
    redis_client: Redis,
    user_id: int,
) -> None:
    key = _get_user_cache_key(user_id)

    try:
        redis_client.delete(key)
    except RedisError:
        logger.warning(
            "Failed to delete user cache: user_id=%s",
            user_id,
            exc_info=True,
        )


def set_user_not_found_cache(
    redis_client: Redis,
    user_id: int,
) -> None:
    key = _get_user_cache_key(user_id)

    try:
        redis_client.set(
            key,
            CacheStatus.NOT_FOUND.value,
            ex=USER_NOT_FOUND_TTL,
            nx=True,
        )
    except RedisError:
        logger.warning(
            "Failed to write negative cache: user_id=%s",
            user_id,
            exc_info=True,
        )
