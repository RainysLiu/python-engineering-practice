from sqlalchemy.orm import Session

from app.exceptions import (
    ConversationNotFoundError,
    UserNotFoundError,
)
from app.models.conversation import Conversation
from app.models.message import Message
from app.repositories import conversation as conversation_repository
from app.repositories import message as message_repository
from app.repositories import user as user_repository


class ConversationService:
    def __init__(self, db: Session) -> None:
        self._db = db

    def create_conversation(
        self,
        user_id: int,
        title: str,
    ) -> Conversation:
        try:
            user = user_repository.get_user_by_id(
                db=self._db,
                user_id=user_id,
            )

            if user is None:
                raise UserNotFoundError(user_id)

            conversation = conversation_repository.create_conversation(
                db=self._db,
                user_id=user_id,
                title=title,
            )

            self._db.commit()

            return conversation

        except Exception:
            self._db.rollback()
            raise

    def get_conversation(
        self,
        conversation_id: int,
        user_id: int,
    ) -> Conversation:
        conversation = conversation_repository.get_conversation_by_id(
            db=self._db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if conversation is None:
            raise ConversationNotFoundError(conversation_id)

        return conversation

    def list_conversations(
        self,
        user_id: int,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Conversation]:
        return conversation_repository.list_conversations(
            db=self._db,
            user_id=user_id,
            offset=offset,
            limit=limit,
        )

    def delete_conversation(
        self,
        conversation_id: int,
        user_id: int,
    ) -> None:
        try:
            conversation = self.get_conversation(
                conversation_id=conversation_id,
                user_id=user_id,
            )

            conversation_repository.delete_conversation(
                db=self._db,
                conversation=conversation,
            )

            self._db.commit()

        except Exception:
            self._db.rollback()
            raise

    def list_messages(
        self,
        conversation_id: int,
        user_id: int,
    ) -> list[Message]:
        self.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        return message_repository.list_messages(
            db=self._db,
            conversation_id=conversation_id,
        )
