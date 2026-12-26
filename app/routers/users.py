from fastapi import APIRouter, status

from app.dependencies import DBSessionDep, RedisClientDep
from app.schemas.user import UserCreate, UserResponse
from app.services.user import UserService

router = APIRouter()


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    user_info: UserCreate,
    db: DBSessionDep,
    redis_client: RedisClientDep,
) -> UserResponse:
    user = UserService.create_user(
        db,
        redis_client,
        user_info.username,
        user_info.email,
    )

    return UserResponse.model_validate(user)


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    redis_client: RedisClientDep,
    db: DBSessionDep,
) -> UserResponse:
    return UserService.get_user_by_id(
        db,
        redis_client,
        user_id,
    )
