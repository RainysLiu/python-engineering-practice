from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import UserNotFoundError
from app.models.user import User
from app.repositories import user as user_repository


class UserAlreadyExistsError(Exception):
    pass


class UserService:
    @staticmethod
    def create_user(
        db: Session,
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
            return user

        except IntegrityError as exc:
            db.rollback()

            duplicate_field = UserService._get_duplicate_field(exc)

            if duplicate_field == "username":
                raise UserAlreadyExistsError("Username already exists") from exc

            if duplicate_field == "email":
                raise UserAlreadyExistsError("Email already exists") from exc

            raise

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
    def get_user_by_id(db: Session, user_id: int) -> User:
        user = user_repository.get_user_by_id(db, user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        return user
