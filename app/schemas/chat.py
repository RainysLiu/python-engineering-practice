from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=4000)
    model: str = "qwen"
    temperature: float | None = Field(default=None, ge=0, lt=2)


class ChatResponse(BaseModel):
    answer: str
    model: str
    usage: int | None = None
