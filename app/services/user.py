import logging

from redis import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import user as user_cache
from app.exceptions import UserNotFoundError
from app.models.user import User
from app.repositories import user as user_repository
from app.schemas.user import UserResponse

logger = logging.getLogger(__name__)


class UserAlreadyExistsError(Exception):
    pass


class UserService:
    @staticmethod
    def create_user(
        db: Session,
        redis_client: Redis,
        username: str,
        email: str,
    ) -> User:
        try:
            if user_repository.get_user_by_username(db, username):
                raise UserAlreadyExistsError("Username already exists")

            if user_repository.get_user_by_email(db, email):
                raise UserAlreadyExistsError("Email already exists")

            user = user_repository.create_user(db, username, email)
            db.commit()
        except IntegrityError as exc:
            db.rollback()

            duplicate_field = UserService._get_duplicate_field(exc)

            if duplicate_field == "username":
                raise UserAlreadyExistsError("Username already exists") from exc

            if duplicate_field == "email":
                raise UserAlreadyExistsError("Email already exists") from exc

            raise

        user_cache.delete_user_cache(redis_client, user.id)
        return user

    @staticmethod
    def _get_duplicate_field(exc: IntegrityError) -> str | None:
        diag = getattr(exc.orig, "diag", None)
        constraint_name = getattr(diag, "constraint_name", None)

        constraint_mapping = {
            "ix_users_username": "username",
            "ix_users_email": "email",
        }

        return constraint_mapping.get(constraint_name) if constraint_name else None

    @staticmethod
    def get_user_by_id(db: Session, redis_client: Redis, user_id: int) -> UserResponse:
        cached_user = user_cache.get_user_cache(redis_client, user_id)

        if cached_user is user_cache.CacheStatus.NOT_FOUND:
            logger.info("Negative cache hit: user_id=%s", user_id)
            raise UserNotFoundError(user_id)

        if isinstance(cached_user, UserResponse):
            logger.info("User cache hit: user_id=%s", user_id)
            return cached_user

        logger.info("User cache miss: user_id=%s", user_id)
        user = user_repository.get_user_by_id(db, user_id)

        if user is None:
            user_cache.set_user_not_found_cache(redis_client, user_id)
            raise UserNotFoundError(user_id)

        user_response = UserResponse.model_validate(user)

        user_cache.set_user_cache(redis_client, user_response)

        return user_response
