from typing import Annotated, TypedDict

from fastapi import Depends, HTTPException, status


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
