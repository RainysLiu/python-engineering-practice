from typing import Annotated, TypedDict, cast

from fastapi import Depends, HTTPException, Request, status
from redis import Redis


class CurrentUser(TypedDict):
    id: int
    name: str
    role: str


def get_current_user() -> CurrentUser:
    return {"id": 1, "name": "Alice", "role": "admin"}


def require_admin(
    current_user: Annotated[
        CurrentUser,
        Depends(get_current_user),
    ],
) -> CurrentUser:
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin permission required",
        )

    return current_user


def get_redis(request: Request) -> Redis:
    return cast(Redis, request.app.state.redis)


RedisClient = Annotated[Redis, Depends(get_redis)]
