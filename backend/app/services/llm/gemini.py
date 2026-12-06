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

logger = logging.getLogger("llm_gemini")


def _sanitize_gemini_schema(schema: Any) -> Any:
    """Strip JSON Schema keys rejected by Gemini functionDeclarations."""
    if isinstance(schema, list):
        return [_sanitize_gemini_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    cleaned: Dict[str, Any] = {}
    for k, v in schema.items():
        if k in ("additionalProperties", "$schema", "title", "default"):
            continue
        cleaned[k] = _sanitize_gemini_schema(v)
    return cleaned


def _convert_openai_tools_to_gemini(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    declarations: List[Dict[str, Any]] = []
    for item in tools:
        fn = item.get("function") if isinstance(item, dict) and item.get("type") == "function" else item
        if not isinstance(fn, dict) or not fn.get("name"):
            continue
        decl: Dict[str, Any] = {
            "name": fn["name"],
            "description": fn.get("description") or "",
        }
        params = fn.get("parameters")
        if isinstance(params, dict) and params.get("properties"):
            decl["parameters"] = _sanitize_gemini_schema(params)
        declarations.append(decl)
    if not declarations:
        return []
    return [{"functionDeclarations": declarations}]


class GeminiProvider(LLMProvider):
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.GEMINI_API_KEY
        if not self.api_key:
            raise ValueError("Gemini API Key is not configured. Please set it in Settings or .env.")
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        self.last_usage: Optional[Dict[str, int]] = None

    def _record_usage(self, data: Dict[str, Any]) -> None:
        """Capture Gemini's usageMetadata."""
        usage = data.get("usageMetadata")
        if not isinstance(usage, dict):
            return
        prompt_tokens = usage.get("promptTokenCount")
        completion_tokens = usage.get("candidatesTokenCount")
        if prompt_tokens is None and completion_tokens is None:
            return
        self.last_usage = {
            "prompt_tokens": int(prompt_tokens or 0),
            "completion_tokens": int(completion_tokens or 0),
            "total_tokens": int(usage.get("totalTokenCount") or 0)
            or int(prompt_tokens or 0) + int(completion_tokens or 0),
        }

    def _convert_messages(self, messages: List[Dict[str, Any]]):
        system_instruction = None
        contents = []

        for msg in messages:
            role = msg.get("role")
            raw_content = msg.get("content", "")
            if role == "system":
                if isinstance(raw_content, list):
                    sys_text = "".join(
                        item.get("text", "")
                        for item in raw_content
                        if isinstance(item, dict) and item.get("type") == "text"
                    )
                else:
                    sys_text = str(raw_content or "")
                if sys_text.strip():
                    system_instruction = {"parts": [{"text": sys_text.strip()}]}
            elif role == "tool":
                fn_name = msg.get("name") or "tool"
                parts = [{
                    "functionResponse": {
                        "name": fn_name,
                        "response": {"result": str(raw_content or "")},
                    }
                }]
                if contents and contents[-1]["role"] == "user":
                    contents[-1]["parts"].extend(parts)
                else:
                    contents.append({"role": "user", "parts": parts})
            elif role == "user":
                parts = []
                if isinstance(raw_content, list):
                    for item in raw_content:
                        if item.get("type") == "text":
                            t = item.get("text", "")
                            if t and t.strip():
                                parts.append({"text": t})
                        elif item.get("type") == "image_url":
                            url = item.get("image_url", {}).get("url", "")
                            if "data:" in url and ";base64," in url:
                                mime, b64 = url.split(";base64,")
                                mime = mime.replace("data:", "")
                                parts.append({"inline_data": {"mime_type": mime, "data": b64}})
                else:
                    txt = str(raw_content or "").strip()
                    if txt:
                        parts.append({"text": txt})
                if parts:
                    if contents and contents[-1]["role"] == "user":
                        contents[-1]["parts"].extend(parts)
                    else:
                        contents.append({"role": "user", "parts": parts})
            elif role == "assistant":
                parts = []
                if isinstance(raw_content, list):
                    txt = "".join(i.get("text", "") for i in raw_content if isinstance(i, dict)).strip()
                else:
                    txt = str(raw_content or "").strip()
                if txt:
                    parts.append({"text": txt})
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function", {}) if isinstance(tc, dict) else {}
                    fn_name = fn.get("name")
                    if fn_name:
                        parts.append({
                            "functionCall": {
                                "name": fn_name,
                                "args": safe_parse_tool_arguments(fn.get("arguments")),
                            }
                        })
                if parts:
                    if contents and contents[-1]["role"] == "model":
                        contents[-1]["parts"].extend(parts)
                    else:
                        contents.append({"role": "model", "parts": parts})

        # Gemini strictly requires the first turn to be 'user'
        while contents and contents[0]["role"] != "user":
            contents.pop(0)

        if not contents:
            contents.append({"role": "user", "parts": [{"text": "你好"}]})

        return system_instruction, contents

    async def chat(
        self,
        messages: List[Dict[str, Any]],
        model: str = "gemini-1.5-flash",
        stream: bool = True,
        temperature: float = 0.7,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        system_instruction, contents = self._convert_messages(messages)

        clean_model = model.replace("models/", "")
        url = f"{self.base_url}/models/{clean_model}:streamGenerateContent?alt=sse"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json"
        }
        gen_config: Dict[str, Any] = {"temperature": temperature}
        if "max_tokens" in kwargs and kwargs["max_tokens"]:
            try:
                gen_config["maxOutputTokens"] = int(kwargs["max_tokens"])
            except (ValueError, TypeError):
                pass

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_config
        }
        if system_instruction:
            payload["systemInstruction"] = system_instruction

        self.last_finish_reason = None
        in_thinking = False

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    raise RuntimeError(f"Gemini API error ({response.status_code}): {error_text.decode('utf-8', errors='replace')}")

                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data_str = line[6:].strip()
                        if not data_str:
                            continue
                        try:
                            data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        self._record_usage(data)
                        candidates = data.get("candidates", [])
                        if candidates:
                            cand = candidates[0]
                            raw_reason = cand.get("finishReason")
                            if raw_reason:
                                if raw_reason in ["MAX_TOKENS", "MAX_OUTPUT_TOKENS"]:
                                    self.last_finish_reason = "length"
                                elif raw_reason in ["SAFETY", "RECITATION", "BLOCKLIST"]:
                                    self.last_finish_reason = "content_filter"
                                elif raw_reason == "STOP":
                                    self.last_finish_reason = "stop"
                                else:
                                    self.last_finish_reason = raw_reason.lower()

                            parts = cand.get("content", {}).get("parts", [])
                            for part in parts:
                                is_thought = bool(part.get("thought"))
                                txt = part.get("text", "")
                                if txt:
                                    if is_thought:
                                        if not in_thinking:
                                            in_thinking = True
                                            yield "<think>\n"
                                        yield txt
                                    else:
                                        if in_thinking:
                                            in_thinking = False
                                            yield "\n</think>\n\n"
                                        yield txt

                if in_thinking:
                    yield "\n</think>\n\n"

    async def chat_with_tools(
        self,
        messages: List[Dict[str, Any]],
        model: str = "gemini-1.5-flash",
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        **kwargs,
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        system_instruction, contents = self._convert_messages(messages)

        clean_model = model.replace("models/", "")
        url = f"{self.base_url}/models/{clean_model}:streamGenerateContent?alt=sse"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        gen_config: Dict[str, Any] = {"temperature": temperature}
        if "max_tokens" in kwargs and kwargs["max_tokens"]:
            try:
                gen_config["maxOutputTokens"] = int(kwargs["max_tokens"])
            except (ValueError, TypeError):
                pass

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_config,
        }
        if system_instruction:
            payload["systemInstruction"] = system_instruction
        if tools:
            gemini_tools = _convert_openai_tools_to_gemini(tools)
            if gemini_tools:
                payload["tools"] = gemini_tools

        self.last_usage = None
        self.last_finish_reason = None

        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as response:
                if response.status_code != 200:
                    error_text = (await response.aread()).decode("utf-8", errors="replace")
                    err = RuntimeError(f"Gemini API error ({response.status_code}): {error_text}")
                    if tools and is_tools_unsupported_error(err):
                        raise ToolsNotSupportedError(str(err)) from err
                    raise err

                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if not data_str:
                        continue
                    try:
                        data = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    self._record_usage(data)
                    candidates = data.get("candidates", [])
                    if not candidates:
                        continue
                    cand = candidates[0]
                    raw_reason = cand.get("finishReason")
                    if raw_reason:
                        if raw_reason in ["MAX_TOKENS", "MAX_OUTPUT_TOKENS"]:
                            self.last_finish_reason = "length"
                        elif raw_reason in ["SAFETY", "RECITATION", "BLOCKLIST"]:
                            self.last_finish_reason = "content_filter"
                        elif raw_reason == "STOP":
                            self.last_finish_reason = "stop"
                        else:
                            self.last_finish_reason = raw_reason.lower()

                    parts = cand.get("content", {}).get("parts", [])
                    for part in parts:
                        fn_call = part.get("functionCall")
                        if isinstance(fn_call, dict) and fn_call.get("name"):
                            args = safe_parse_tool_arguments(fn_call.get("args"))
                            yield LLMStreamEvent(
                                type="tool_call",
                                tool_call=ToolCall(
                                    id=f"call_{uuid.uuid4().hex[:12]}",
                                    name=str(fn_call["name"]),
                                    arguments=args,
                                    raw_arguments=json.dumps(args, ensure_ascii=False),
                                ),
                            )
                            continue

                        is_thought = bool(part.get("thought"))
                        txt = part.get("text", "")
                        if txt:
                            yield LLMStreamEvent(
                                type="thinking" if is_thought else "text",
                                text=txt,
                            )

    async def complete(
        self,
        messages: List[Dict[str, Any]],
        model: str = "gemini-1.5-flash",
        temperature: float = 0.7,
        **kwargs
    ) -> str:
        res = []
        async for chunk in self.chat(messages, model=model, stream=False, temperature=temperature, **kwargs):
            res.append(chunk)
        return "".join(res)
