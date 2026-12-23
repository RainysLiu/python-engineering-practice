from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.user import UserCreate, UserResponse
from app.services.user import UserService

router = APIRouter()


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    user_info: UserCreate,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = UserService.create_user(
        db,
        user_info.username,
        user_info.email,
    )

    return UserResponse.model_validate(user)


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = UserService.get_user_by_id(
        db,
        user_id,
    )

    return UserResponse.model_validate(user)
