"""Shared data structures and error helpers for native LLM tool calling."""

from dataclasses import dataclass, field
import json
from typing import Any, Dict, Literal, Optional


class ToolsNotSupportedError(RuntimeError):
    """Raised when the target model or upstream provider does not support native tool calling."""


@dataclass
class ToolCall:
    """A single structured tool invocation requested by an LLM."""

    id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    raw_arguments: str = ""


@dataclass
class LLMStreamEvent:
    """Normalized streaming event emitted by ``LLMProvider.chat_with_tools``."""

    type: Literal["text", "thinking", "tool_call"]
    text: str = ""
    tool_call: Optional[ToolCall] = None


def safe_parse_tool_arguments(raw: Any) -> Dict[str, Any]:
    """Best-effort parse of tool arguments into a JSON object dict."""
    if isinstance(raw, dict):
        return raw
    if raw is None:
        return {}
    s = str(raw).strip()
    if not s:
        return {}
    try:
        parsed = json.loads(s)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError:
        # Try salvaging common trailing garbage or markdown fences
        cleaned = s.strip("`").strip()
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"_raw": s}


def is_tools_unsupported_error(err: Exception) -> bool:
    """Detect upstream API errors indicating a model/endpoint does not support tools."""
    err_str = str(err)
    if hasattr(err, "response") and getattr(err.response, "text", None):
        try:
            err_str += " " + str(err.response.text)
        except Exception:
            pass
    lowered = err_str.lower()
    markers = (
        "no endpoints found that support tool use",
        "support tool use",
        "does not support tools",
        "does not support tool",
        "does not support function calling",
        "tool use is not supported",
        "tools are not supported",
        "tools is not supported",
        "function calling is not supported",
        "function calling is not enabled",
        "unrecognized request argument supplied: tools",
        "invalid parameter: tools",
        "unsupported parameter: 'tools'",
    )
    return any(m in lowered for m in markers)
