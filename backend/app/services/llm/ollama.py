import json
import logging
import uuid
import httpx
from typing import AsyncGenerator, List, Dict, Any, Optional
from app.services.llm.base import LLMProvider
from app.services.llm.types import (
    LLMStreamEvent,
    ToolCall,
    ToolsNotSupportedError,
    is_tools_unsupported_error,
    safe_parse_tool_arguments,
)
from app.core.config import settings

logger = logging.getLogger("llm_ollama")


class OllamaProvider(LLMProvider):
    def __init__(self, base_url: Optional[str] = None):
        raw_base = base_url or settings.OLLAMA_BASE_URL
        if not raw_base or not str(raw_base).strip():
            raise ValueError(
                "Ollama service address is not configured. Please set OLLAMA_BASE_URL in .env."
            )
        self.base_url = str(raw_base).rstrip("/")
        self.last_usage: Optional[Dict[str, int]] = None

    def _record_usage(self, data: Dict[str, Any]) -> None:
        """Capture prompt_eval_count and eval_count from an Ollama response object."""
        prompt_tokens = data.get("prompt_eval_count")
        completion_tokens = data.get("eval_count")
        if prompt_tokens is None and completion_tokens is None:
            return
        prompt_tokens = int(prompt_tokens or 0)
        completion_tokens = int(completion_tokens or 0)
        previous = self.last_usage or {"prompt_tokens": 0, "completion_tokens": 0}
        prompt_tokens = max(prompt_tokens, previous["prompt_tokens"])
        completion_tokens = max(completion_tokens, previous["completion_tokens"])
        self.last_usage = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        }

    def _prepare_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize messages, converting OpenAI-style multimodal & tool parts to Ollama's format."""
        clean_messages = []
        for msg in messages:
            role = msg.get("role")
            raw_content = msg.get("content", "")
            if role == "tool":
                clean_messages.append({
                    "role": "tool",
                    "content": str(raw_content or ""),
                })
                continue
            if role == "assistant" and msg.get("tool_calls"):
                ollama_calls = []
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function", {}) if isinstance(tc, dict) else {}
                    if fn.get("name"):
                        ollama_calls.append({
                            "function": {
                                "name": fn["name"],
                                "arguments": safe_parse_tool_arguments(fn.get("arguments")),
                            }
                        })
                entry: Dict[str, Any] = {
                    "role": "assistant",
                    "content": str(raw_content or ""),
                }
                if ollama_calls:
                    entry["tool_calls"] = ollama_calls
                clean_messages.append(entry)
                continue

            if isinstance(raw_content, list):
                text_parts = []
                images = []
                for item in raw_content:
                    if item.get("type") == "text":
                        text_parts.append(item.get("text", ""))
                    elif item.get("type") == "image_url":
                        url = item.get("image_url", {}).get("url", "")
                        if ";base64," in url:
                            images.append(url.split(";base64,", 1)[1])
                entry = {"role": role, "content": "".join(text_parts)}
                if images:
                    entry["images"] = images
                clean_messages.append(entry)
            else:
                clean_messages.append({"role": role, "content": str(raw_content)})
        return clean_messages

    async def chat(
        self,
        messages: List[Dict[str, Any]],
        model: str = "llama3:latest",
        stream: bool = True,
        temperature: float = 0.7,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        url = f"{self.base_url}/api/chat"
        formatted_messages = self._prepare_messages(messages)
        options: Dict[str, Any] = {"temperature": temperature}
        if "max_tokens" in kwargs and kwargs["max_tokens"]:
            try:
                options["num_predict"] = int(kwargs["max_tokens"])
            except (ValueError, TypeError):
                pass

        payload = {
            "model": model,
            "messages": formatted_messages,
            "stream": stream,
            "options": options
        }
        self.last_finish_reason = None
        in_thinking = False

        async with httpx.AsyncClient(timeout=180.0) as client:
            async with client.stream("POST", url, json=payload) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    raise RuntimeError(f"Ollama error ({response.status_code}): {error_text.decode('utf-8', errors='replace')}")

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    self._record_usage(data)
                    msg_obj = data.get("message", {})
                    thinking_text = msg_obj.get("thinking", "")
                    content = msg_obj.get("content", "")

                    if thinking_text:
                        if not in_thinking:
                            in_thinking = True
                            yield "<think>\n"
                        yield thinking_text

                    if content:
                        if in_thinking:
                            in_thinking = False
                            yield "\n</think>\n\n"
                        yield content

                    if data.get("done"):
                        self.last_finish_reason = data.get("done_reason") or "stop"

                if in_thinking:
                    yield "\n</think>\n\n"

    async def chat_with_tools(
        self,
        messages: List[Dict[str, Any]],
        model: str = "llama3:latest",
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        **kwargs,
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        url = f"{self.base_url}/api/chat"
        formatted_messages = self._prepare_messages(messages)
        options: Dict[str, Any] = {"temperature": temperature}
        if "max_tokens" in kwargs and kwargs["max_tokens"]:
            try:
                options["num_predict"] = int(kwargs["max_tokens"])
            except (ValueError, TypeError):
                pass

        payload: Dict[str, Any] = {
            "model": model,
            "messages": formatted_messages,
            "stream": True,
            "options": options,
        }
        if tools:
            payload["tools"] = tools

        self.last_usage = None
        self.last_finish_reason = None

        async with httpx.AsyncClient(timeout=180.0) as client:
            async with client.stream("POST", url, json=payload) as response:
                if response.status_code != 200:
                    error_text = (await response.aread()).decode("utf-8", errors="replace")
                    err = RuntimeError(f"Ollama error ({response.status_code}): {error_text}")
                    if tools and is_tools_unsupported_error(err):
                        raise ToolsNotSupportedError(str(err)) from err
                    raise err

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    self._record_usage(data)
                    msg_obj = data.get("message", {})
                    thinking_text = msg_obj.get("thinking", "")
                    content = msg_obj.get("content", "")
                    if thinking_text:
                        yield LLMStreamEvent(type="thinking", text=thinking_text)
                    if content:
                        yield LLMStreamEvent(type="text", text=content)

                    raw_tool_calls = msg_obj.get("tool_calls") or []
                    for tc in raw_tool_calls:
                        fn = tc.get("function", {}) if isinstance(tc, dict) else {}
                        fn_name = fn.get("name")
                        if not fn_name:
                            continue
                        args = safe_parse_tool_arguments(fn.get("arguments"))
                        yield LLMStreamEvent(
                            type="tool_call",
                            tool_call=ToolCall(
                                id=f"call_{uuid.uuid4().hex[:12]}",
                                name=str(fn_name),
                                arguments=args,
                                raw_arguments=json.dumps(args, ensure_ascii=False),
                            ),
                        )

                    if data.get("done"):
                        self.last_finish_reason = data.get("done_reason") or "stop"

    async def complete(
        self,
        messages: List[Dict[str, Any]],
        model: str = "llama3:latest",
        temperature: float = 0.7,
        **kwargs
    ) -> str:
        url = f"{self.base_url}/api/chat"
        formatted_messages = self._prepare_messages(messages)
        options: Dict[str, Any] = {"temperature": temperature}
        if "max_tokens" in kwargs and kwargs["max_tokens"]:
            try:
                options["num_predict"] = int(kwargs["max_tokens"])
            except (ValueError, TypeError):
                pass

        payload = {
            "model": model,
            "messages": formatted_messages,
            "stream": False,
            "options": options
        }
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            self._record_usage(data)
            if data.get("done"):
                self.last_finish_reason = data.get("done_reason") or "stop"
            msg = data.get("message", {})
            thinking = msg.get("thinking", "")
            content = msg.get("content", "")
            if thinking:
                return f"<think>\n{thinking}\n</think>\n\n{content}"
            return content
