from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=4000)
    temperature: float | None = Field(default=None, ge=0, lt=2)


class ChatResponse(BaseModel):
    answer: str
    model: str
    usage: int | None = None


class ChatStreamMessage(BaseModel):
    event: Literal["message"] = "message"
    content: str


class ChatStreamDone(BaseModel):
    event: Literal["done"] = "done"
    model: str
    usage: int | None = None


class ChatStreamCancelled(BaseModel):
    event: Literal["cancelled"] = "cancelled"
    message_id: int


type ChatStreamEvent = (ChatStreamMessage | ChatStreamDone | ChatStreamCancelled)


class ChatStreamError(BaseModel):
    event: Literal["error"] = "error"
    code: int
    message: str


type SSEEvent = ChatStreamEvent | ChatStreamError


class ChatCancellationResponse(BaseModel):
    message_id: int
    cancel_requested: Literal[True] = True
