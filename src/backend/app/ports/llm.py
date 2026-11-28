from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LlmReply:
    text: str
    input_tokens: int
    output_tokens: int
    truncated: bool = False


class LlmProvider(Protocol):
    async def complete(self, system: str, user: str) -> LlmReply: ...


class FakeLlmProvider:
    def __init__(self, text: str = "Consulte el estado en el portal.") -> None:
        self.text = text
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system: str, user: str) -> LlmReply:
        self.calls.append((system, user))
        return LlmReply(self.text, 0, 0)
