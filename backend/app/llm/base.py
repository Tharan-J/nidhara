"""Abstract LLM provider interface and typed message/tool-calling contracts."""

from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel, Field


class ToolDefinition(BaseModel):
    """JSON-Schema tool definition exposed to the LLM."""

    name: str
    description: str
    parameters: dict[str, Any]


class ToolCallRequest(BaseModel):
    """A tool call requested by the LLM."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    thought_signature: str | None = None


class TokenUsage(BaseModel):
    """Token counts reported by the LLM provider."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    """Normalized response from an LLM provider."""

    text: str = ""
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    model: str
    provider: str
    retry_count: int = 0


class LLMProviderAdapter(ABC):
    """Provider adapter interface supporting genuine tool/function calling."""

    @abstractmethod
    def generate_with_tools(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        """Invoke the LLM with conversation history and tool declarations."""
