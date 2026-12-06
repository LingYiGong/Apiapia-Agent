"""Unit tests for native LLM tool-calling helpers, browser SSRF guard, and multi-step Agent Loop."""

import asyncio
import sys
import unittest
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

# Ensure backend/ is on sys.path when invoked from repo root
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.agent.orchestrator import AgentRunResult, run_agent_loop
from app.services.agent.tools import ToolContext, ToolOutcome, ToolRegistry, ToolSpec
from app.services.browser.session import (
    BrowserError,
    BrowserManager,
    _detect_captcha,
    normalize_target_url,
)
from app.services.llm.base import LLMProvider
from app.services.llm.types import (
    LLMStreamEvent,
    ToolCall,
    ToolsNotSupportedError,
    is_tools_unsupported_error,
    safe_parse_tool_arguments,
)


class _ScriptedProvider(LLMProvider):
    """Deterministic fake provider yielding scripted LLMStreamEvent sequences per round."""

    def __init__(self, rounds: List[List[LLMStreamEvent]], fail_round_1_unsupported: bool = False):
        self.rounds = list(rounds)
        self.fail_round_1_unsupported = fail_round_1_unsupported
        self.calls: List[Dict[str, Any]] = []

    async def chat(self, messages, model, stream=True, temperature=0.7, **kwargs):
        yield "fallback"

    async def complete(self, messages, model, temperature=0.7, **kwargs):
        return "fallback"

    async def chat_with_tools(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.7,
        **kwargs,
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        self.calls.append({"messages": list(messages), "tools": tools})
        if self.fail_round_1_unsupported:
            raise ToolsNotSupportedError("Model does not support tool use")
        idx = len(self.calls) - 1
        events = self.rounds[idx] if idx < len(self.rounds) else []
        self.last_usage = {"prompt_tokens": 100, "completion_tokens": 25, "total_tokens": 125}
        self.last_finish_reason = "stop"
        self.last_model = model
        for ev in events:
            yield ev


class TestLLMToolTypes(unittest.TestCase):
    def test_safe_parse_tool_arguments(self):
        self.assertEqual(safe_parse_tool_arguments('{"url": "https://example.com"}'), {"url": "https://example.com"})
        self.assertEqual(safe_parse_tool_arguments({"a": 1}), {"a": 1})
        self.assertEqual(safe_parse_tool_arguments(""), {})
        self.assertIn("_raw", safe_parse_tool_arguments("not json at all"))

    def test_is_tools_unsupported_error(self):
        self.assertTrue(is_tools_unsupported_error(RuntimeError("No endpoints found that support tool use")))
        self.assertTrue(is_tools_unsupported_error(RuntimeError("llama2 does not support tools")))
        self.assertFalse(is_tools_unsupported_error(RuntimeError("Rate limit exceeded")))


class TestBrowserGuards(unittest.IsolatedAsyncioTestCase):
    def test_normalize_target_url(self):
        self.assertEqual(normalize_target_url("github.com/trending"), "https://github.com/trending")
        self.assertEqual(normalize_target_url("https://example.com"), "https://example.com")
        with self.assertRaises(BrowserError):
            normalize_target_url("   ")

    def test_captcha_detection(self):
        self.assertTrue(_detect_captcha("Just a moment...", "Checking if the site connection is secure"))
        self.assertTrue(_detect_captcha("验证", "请完成安全验证后继续"))
        self.assertFalse(_detect_captcha("GitHub Trending", "Trending repositories on GitHub today"))

    async def test_ssrf_blocks_internal_urls(self):
        mgr = BrowserManager()
        session = mgr.create_session(locale="zh-CN")
        for bad_url in (
            "http://127.0.0.1:8000/api/health",
            "http://localhost:5432",
            "http://192.168.1.1/",
            "http://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
        ):
            with self.assertRaises(BrowserError):
                await session.open_url(bad_url)
        await session.close()


class TestAgentOrchestrator(unittest.IsolatedAsyncioTestCase):
    async def test_multi_step_tool_loop_and_token_accumulation(self):
        visited: List[str] = []

        async def fake_open(args: Dict[str, Any], ctx: ToolContext) -> ToolOutcome:
            visited.append(f"open:{args.get('url')}")
            return ToolOutcome(
                llm_text="URL: https://example.com\n[1] <a> Details",
                ui_result={"url": args.get("url"), "title": "Example"},
            )

        async def fake_click(args: Dict[str, Any], ctx: ToolContext) -> ToolOutcome:
            visited.append(f"click:{args.get('element_id')}")
            return ToolOutcome(
                llm_text="URL: https://example.com/details\nPrice: $42",
                ui_result={"url": "https://example.com/details", "title": "Details"},
            )

        registry = ToolRegistry()
        registry.register(ToolSpec(name="browser_open", description="open", parameters={"type": "object", "properties": {}}, handler=fake_open))
        registry.register(ToolSpec(name="browser_click", description="click", parameters={"type": "object", "properties": {}}, handler=fake_click))

        provider = _ScriptedProvider(
            rounds=[
                [LLMStreamEvent(type="tool_call", tool_call=ToolCall(id="c1", name="browser_open", arguments={"url": "https://example.com"}))],
                [LLMStreamEvent(type="tool_call", tool_call=ToolCall(id="c2", name="browser_click", arguments={"element_id": 1}))],
                [LLMStreamEvent(type="text", text="价格是 $42。")],
            ]
        )

        ctx = ToolContext(user_id="u1", conversation_id="conv1", browser_enabled=False)
        run_res = AgentRunResult()
        events = []
        async for ev in run_agent_loop(
            provider=provider,
            messages=[{"role": "user", "content": "查一下 example.com 详情页价格"}],
            model="test-model",
            registry=registry,
            ctx=ctx,
            run_result=run_res,
            max_steps=5,
        ):
            events.append(ev)

        self.assertEqual(visited, ["open:https://example.com", "click:1"])
        self.assertEqual(run_res.steps_executed, 3)
        self.assertEqual(run_res.tool_calls_executed, 2)
        self.assertEqual(run_res.prompt_tokens, 300)
        self.assertEqual(run_res.completion_tokens, 75)
        self.assertEqual(run_res.total_tokens, 375)
        text_out = "".join(e.text for e in events if e.type == "text")
        self.assertEqual(text_out, "价格是 $42。")

    async def test_tools_not_supported_raises_for_fallback(self):
        registry = ToolRegistry()
        provider = _ScriptedProvider(rounds=[], fail_round_1_unsupported=True)
        ctx = ToolContext(user_id="u1", conversation_id="conv1", browser_enabled=False)
        run_res = AgentRunResult()

        with self.assertRaises(ToolsNotSupportedError):
            async for _ in run_agent_loop(
                provider=provider,
                messages=[{"role": "user", "content": "hi"}],
                model="legacy-model",
                registry=registry,
                ctx=ctx,
                run_result=run_res,
            ):
                pass

    async def test_repeated_identical_tool_call_blocked(self):
        call_count = 0

        async def fake_scroll(args: Dict[str, Any], ctx: ToolContext) -> ToolOutcome:
            nonlocal call_count
            call_count += 1
            return ToolOutcome(llm_text="same page", ui_result={"ok": True})

        registry = ToolRegistry()
        registry.register(ToolSpec(name="browser_scroll", description="scroll", parameters={"type": "object", "properties": {}}, handler=fake_scroll))

        same_call = lambda cid: [LLMStreamEvent(type="tool_call", tool_call=ToolCall(id=cid, name="browser_scroll", arguments={"direction": "down"}))]
        provider = _ScriptedProvider(
            rounds=[
                same_call("c1"),
                same_call("c2"),
                same_call("c3"),
                [LLMStreamEvent(type="text", text="已停止重复滚动。")],
            ]
        )

        ctx = ToolContext(user_id="u1", conversation_id="conv1", browser_enabled=False)
        run_res = AgentRunResult()
        tool_results = []
        async for ev in run_agent_loop(
            provider=provider,
            messages=[{"role": "user", "content": "scroll"}],
            model="test-model",
            registry=registry,
            ctx=ctx,
            run_result=run_res,
            max_steps=5,
        ):
            if ev.type == "tool_result":
                tool_results.append(ev.result)

        # Third identical call must be blocked by the loop guard without invoking handler
        self.assertEqual(call_count, 2)
        self.assertIn("error", tool_results[2])


if __name__ == "__main__":
    unittest.main()
