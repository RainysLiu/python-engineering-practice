import json
from collections.abc import Generator

from app.llm.exceptions import LLMError
from app.llm.schemas import LLMStreamChunk


def make_chat_stream() -> Generator[LLMStreamChunk]:
    yield LLMStreamChunk(content="Hello")
    yield LLMStreamChunk(content=" World")
    yield LLMStreamChunk(total_tokens=100)


def make_broken_chat_stream() -> Generator[LLMStreamChunk]:
    yield LLMStreamChunk(content="Hello")
    yield LLMStreamChunk(content=" World")

    raise LLMError("Connection interrupted")


def parse_sse_events(
    text: str,
) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []

    assert text.endswith("\n\n")

    for block in text.removesuffix("\n\n").split("\n\n"):
        event_line, data_line = block.splitlines()

        assert event_line.startswith("event: ")
        assert data_line.startswith("data: ")

        event = event_line.removeprefix("event: ")
        data = json.loads(data_line.removeprefix("data: "))

        assert isinstance(data, dict)

        events.append((event, data))

    return events
