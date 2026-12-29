from typing import Literal

from pydantic import BaseModel


class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMResponse(BaseModel):
    content: str
    model: str
    total_tokens: int | None = None


class LLMStreamChunk(BaseModel):
    content: str = ""
    total_tokens: int | None = None
