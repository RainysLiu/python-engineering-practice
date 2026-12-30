class UserNotFoundError(Exception):
    def __init__(self, user_id: int):
        self.user_id = user_id
        super().__init__(f"User {user_id} not found")


class UserAlreadyExistsError(Exception):
    pass


class ConversationNotFoundError(Exception):
    def __init__(self, conversation_id: int) -> None:
        self.conversation_id = conversation_id
        super().__init__(f"Conversation {conversation_id} not found")


class MessageStateConflictError(Exception):
    def __init__(self, message_id: int) -> None:
        self.message_id = message_id
        super().__init__(f"Message {message_id} is no longer generating")


class ConversationBusyError(Exception):
    def __init__(self, conversation_id: int) -> None:
        self.conversation_id = conversation_id

        super().__init__(
            f"Conversation {conversation_id} is already generating a response"
        )
