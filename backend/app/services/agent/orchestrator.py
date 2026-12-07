"""Multi-step ReAct Agent Orchestrator built on LLMProvider.chat_with_tools."""

import asyncio
from dataclasses import dataclass, field
import json
import logging
import time
from typing import Any, AsyncGenerator, Dict, List, Literal, Optional, Tuple

from app.services.agent.tools import ToolContext, ToolRegistry
from app.services.llm.base import LLMProvider
from app.services.llm.types import ToolCall, ToolsNotSupportedError

logger = logging.getLogger("agent_orchestrator")


@dataclass
class AgentEvent:
    """Structured event emitted by ``run_agent_loop`` for HTTP SSE or background workers."""

    type: Literal["thinking", "text", "tool_call", "tool_result", "sse_event"]
    text: str = ""
    tool_call_id: str = ""
    tool_name: str = ""
    args: Optional[Dict[str, Any]] = None
    result: Any = None
    sse_payload: Optional[Dict[str, Any]] = None


@dataclass
class AgentRunResult:
    """Aggregated telemetry across all rounds of a single agent turn."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    steps_executed: int = 0
    tool_calls_executed: int = 0
    finish_reason: Optional[str] = None
    last_model: Optional[str] = None
    hit_step_limit: bool = False

    def absorb_provider_stats(self, provider: LLMProvider) -> None:
        usage = getattr(provider, "last_usage", None) or {}
        if usage:
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            tt = int(usage.get("total_tokens") or (pt + ct))
            self.prompt_tokens += pt
            self.completion_tokens += ct
            self.total_tokens += tt
        if getattr(provider, "last_model", None):
            self.last_model = provider.last_model
        if getattr(provider, "last_finish_reason", None):
            self.finish_reason = provider.last_finish_reason


def _call_signature(tc: ToolCall) -> str:
    try:
        args_key = json.dumps(tc.arguments, ensure_ascii=False, sort_keys=True)
    except Exception:
        args_key = str(tc.arguments)
    return f"{tc.name}:{args_key}"


async def run_agent_loop(
    provider: LLMProvider,
    messages: List[Dict[str, Any]],
    model: str,
    registry: ToolRegistry,
    ctx: ToolContext,
    run_result: AgentRunResult,
    *,
    temperature: float = 0.7,
    extra_llm_kwargs: Optional[Dict[str, Any]] = None,
    max_steps: int = 10,
    max_tool_calls_per_step: int = 4,
    max_total_seconds: float = 240.0,
) -> AsyncGenerator[AgentEvent, None]:
    """
    Execute a multi-step native tool-calling loop.

    Raises ``ToolsNotSupportedError`` on step 1 if the model rejects ``tools`` before
    producing any output, allowing the caller to fall back cleanly to legacy streaming.
    """
    working_messages: List[Dict[str, Any]] = [dict(m) for m in messages]
    tool_schemas = registry.openai_schemas()
    kwargs = dict(extra_llm_kwargs or {})
    loop_started = time.time()
    recent_signatures: List[str] = []
    emitted_any_text = False

    for step in range(1, max_steps + 1):
        if time.time() - loop_started > max_total_seconds:
            logger.warning("Agent loop hit total duration budget (%.0fs)", max_total_seconds)
            run_result.hit_step_limit = True
            break

        # If user took over the browser between steps, pause cleanly until they hand control back
        if ctx.browser_session is not None and ctx.browser_session.paused_by_user:
            await ctx.browser_session.wait_if_paused()
            if ctx.browser_session.user_modified_since_agent and ctx.browser_session.has_open_page():
                ctx.browser_session.user_modified_since_agent = False
                try:
                    from app.services.agent.tools import _format_browser_snapshot_for_llm

                    fresh_snap = await ctx.browser_session.snapshot()
                    img_bytes, meta = await ctx.browser_session.capture_live_frame(quality=58)
                    yield AgentEvent(
                        type="sse_event",
                        sse_payload=ctx.browser_session.build_frame_event_payload(img_bytes, meta),
                    )
                    working_messages.append({
                        "role": "user",
                        "content": (
                            "【用户刚刚接管并操作了浏览器，随后交回给你继续】\n"
                            "以下是用户操作后的当前页面最新状态：\n\n"
                            + _format_browser_snapshot_for_llm(fresh_snap)
                        ),
                    })
                except Exception as sync_err:
                    logger.debug("Failed to refresh browser state after user takeover: %s", sync_err)

        run_result.steps_executed = step
        step_text_parts: List[str] = []
        step_tool_calls: List[ToolCall] = []

        try:
            async for ev in provider.chat_with_tools(
                messages=working_messages,
                model=model,
                tools=tool_schemas if tool_schemas else None,
                temperature=temperature,
                **kwargs,
            ):
                if ev.type == "thinking" and ev.text:
                    yield AgentEvent(type="thinking", text=ev.text)
                elif ev.type == "text" and ev.text:
                    emitted_any_text = True
                    step_text_parts.append(ev.text)
                    yield AgentEvent(type="text", text=ev.text)
                elif ev.type == "tool_call" and ev.tool_call is not None:
                    step_tool_calls.append(ev.tool_call)
        except ToolsNotSupportedError:
            if step == 1 and not emitted_any_text and not step_tool_calls:
                raise
            logger.warning("ToolsNotSupportedError mid-loop at step %d; ending loop.", step)
            break

        run_result.absorb_provider_stats(provider)

        # No tool calls -> model has delivered its final answer
        if not step_tool_calls:
            break

        # Cap tool calls per step to prevent runaway fan-out
        selected_calls = step_tool_calls[:max_tool_calls_per_step]

        # Record assistant tool-call turn in working_messages
        assistant_msg: Dict[str, Any] = {
            "role": "assistant",
            "content": "".join(step_text_parts),
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                    },
                }
                for tc in selected_calls
            ],
        }
        working_messages.append(assistant_msg)

        # If text was already streamed before tool calls, add a clean paragraph separator
        # before the next round's text streams out.
        if step_text_parts and "".join(step_text_parts).strip():
            yield AgentEvent(type="text", text="\n\n")

        # Execute each tool call sequentially (browser session is stateful!)
        for tc in selected_calls:
            run_result.tool_calls_executed += 1
            sig = _call_signature(tc)
            repeated_count = sum(1 for prev in recent_signatures[-4:] if prev == sig)
            recent_signatures.append(sig)

            yield AgentEvent(
                type="tool_call",
                tool_call_id=tc.id,
                tool_name=tc.name,
                args=tc.arguments,
            )

            if repeated_count >= 2:
                loop_guard_msg = (
                    f"检测到连续重复调用相同操作 `{tc.name}` 且参数完全一致，已阻止本次重复执行。"
                    "请换一种操作方式，或直接根据已有信息回答用户。"
                )
                yield AgentEvent(
                    type="tool_result",
                    tool_call_id=tc.id,
                    tool_name=tc.name,
                    result={"error": loop_guard_msg},
                )
                working_messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": loop_guard_msg,
                })
                continue

            outcome = await registry.execute(tc.name, tc.arguments, ctx)

            for sse_item in outcome.sse_events:
                yield AgentEvent(type="sse_event", sse_payload=sse_item)

            yield AgentEvent(
                type="tool_result",
                tool_call_id=tc.id,
                tool_name=tc.name,
                result=outcome.ui_result,
            )

            working_messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "name": tc.name,
                "content": outcome.llm_text,
            })

        # If we just finished the final allowed step and still did tool calls, force a final wrap-up turn
        if step == max_steps:
            run_result.hit_step_limit = True
            working_messages.append({
                "role": "user",
                "content": "你已达到本次对话的最大工具操作步数上限，请立即停止调用工具，根据目前已经获取的全部信息直接给出清晰完整的最终回答。",
            })
            async for ev in provider.chat_with_tools(
                messages=working_messages,
                model=model,
                tools=None,
                temperature=temperature,
                **kwargs,
            ):
                if ev.type == "thinking" and ev.text:
                    yield AgentEvent(type="thinking", text=ev.text)
                elif ev.type == "text" and ev.text:
                    yield AgentEvent(type="text", text=ev.text)
            run_result.absorb_provider_stats(provider)
            break
