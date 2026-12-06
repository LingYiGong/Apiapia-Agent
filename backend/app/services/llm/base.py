from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Dict, List, Optional

from app.services.llm.types import LLMStreamEvent, ToolsNotSupportedError


class LLMProvider(ABC):
    """Abstract base class for all LLM providers."""

    last_usage: Optional[Dict[str, int]] = None
    last_finish_reason: Optional[str] = None
    last_model: Optional[str] = None

    @abstractmethod
    async def chat(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        stream: bool = True,
        temperature: float = 0.7,
        **kwargs,
    ) -> AsyncGenerator[str, None]:
        """Stream response chunks from the LLM."""
        pass

    @abstractmethod
    async def complete(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        temperature: float = 0.7,
        **kwargs,
    ) -> str:
        """Non-streaming one-off completion."""
        pass

    async def chat_with_tools(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        **kwargs,
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        """Stream structured text/thinking/tool_call events with native tool calling."""
        if tools:
            raise ToolsNotSupportedError(
                f"Provider {type(self).__name__} does not implement native tool calling."
            )
        async for chunk in self.chat(
            messages=messages,
            model=model,
            stream=True,
            temperature=temperature,
            **kwargs,
        ):
            yield LLMStreamEvent(type="text", text=chunk)
