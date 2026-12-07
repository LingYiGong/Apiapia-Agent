import asyncio
import base64
import json
import logging
import re
import time
import urllib.parse
from datetime import datetime, timezone
from typing import AsyncGenerator, List, Dict, Any, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db, AsyncSessionLocal
from app.core.config import settings as app_settings
from app.core.errors import ApiError
from app.core.i18n import get_locale, language_name, tr
from app.models.user import User
from app.models.conversation import Conversation, Message, MediaAsset
from app.models.setting import UserSetting
from app.schemas.chat import ChatRequest
from app.api.v1.deps import get_current_user
from app.services.catalog import check_user_can_use_model, has_full_model_access, get_model_context_length
from app.services.agent import (
    AGENT_BROWSER_SYSTEM_HINT,
    AgentRunResult,
    ToolContext,
    build_agent_tool_registry,
    run_agent_loop,
)
from app.services.browser import browser_manager
from app.services.llm.factory import get_llm_provider, detect_provider
from app.services.llm.types import ToolsNotSupportedError
from app.services.memory.retrieval import (
    retrieve_relevant_memories,
    should_retrieve_memories,
    enrich_query_with_conversation_context,
)
from app.services.memory.extraction import schedule_memory_extraction
from app.services.memory.dreaming import schedule_dreaming
from app.services.document_parser import parse_attachment, fetch_and_parse_url, extract_urls
from app.services.search import (
    web_search_service,
    evaluate_and_generate_search_query,
)
from app.services.image_gen import should_generate_image, image_gen_service
from app.services.video_gen import should_generate_video, video_gen_service
from app.services.media_storage import (
    MEDIA_IMAGE_PATH_PREFIX,
    store_generated_image,
    store_generated_video,
    store_uploaded_image,
    media_storage,
)
from app.services.prompt import build_system_prompt
from app.services.prompt.localized import memory_text
from app.services.deterministic import evaluate_deterministic_context
from app.services.context_manager import (
    sanitize_untrusted_content,
    assemble_quoted_reply_prompt,
    truncate_conversation_history_with_stats,
    normalize_messages_payload,
    apply_prompt_cache_markers,
    append_system_context,
    estimate_token_count,
)

router = APIRouter(prefix="/chat", tags=["chat"])

logger = logging.getLogger("chat_api")
_background_persist_tasks: set = set()


async def drain_background_tasks(timeout: float = 10.0) -> None:
    """Wait for pending background persistence tasks to finish before server shutdown."""
    pending = [t for t in list(_background_persist_tasks) if not t.done()]
    if not pending:
        return
    logger.info("Draining %d background persistence task(s) (timeout=%.1fs)...", len(pending), timeout)
    done, still_pending = await asyncio.wait(pending, timeout=timeout)
    for task in done:
        try:
            exc = task.exception()
            if exc:
                logger.warning("Background persistence task ended with error during drain: %s", exc)
        except asyncio.CancelledError:
            pass
    if still_pending:
        logger.warning("%d background persistence task(s) did not finish within %.1fs; cancelling.", len(still_pending), timeout)
        for task in still_pending:
            task.cancel()


def _format_llm_error(exc: Exception) -> tuple[str, str]:
    """Map an upstream LLM exception to (error_code, localized_message)."""
    status_code = getattr(exc, "status_code", None)
    raw_msg = str(exc or "")
    lower_msg = raw_msg.lower()

    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or "timeout" in lower_msg or "timed out" in lower_msg:
        return "LLM_ERROR_TIMEOUT", tr("LLM_ERROR_TIMEOUT")
    if status_code in (401, 403) or "invalid api key" in lower_msg or "authentication" in lower_msg or "unauthorized" in lower_msg:
        return "LLM_ERROR_AUTH", tr("LLM_ERROR_AUTH")
    if status_code == 402 or "insufficient" in lower_msg or "credit" in lower_msg or "quota" in lower_msg or "billing" in lower_msg:
        return "LLM_ERROR_QUOTA", tr("LLM_ERROR_QUOTA")
    if status_code == 429 or "rate limit" in lower_msg or "too many requests" in lower_msg:
        return "LLM_ERROR_RATE_LIMIT", tr("LLM_ERROR_RATE_LIMIT")
    if status_code == 400 and any(k in lower_msg for k in ("context_length", "context length", "maximum context", "too many tokens", "max_tokens")):
        return "LLM_ERROR_CONTEXT_LENGTH", tr("LLM_ERROR_CONTEXT_LENGTH")
    if status_code in (500, 502, 503, 504):
        return "LLM_ERROR_UPSTREAM", tr("LLM_ERROR_UPSTREAM", detail=f"HTTP {status_code}")

    detail = raw_msg.strip().splitlines()[0][:240] if raw_msg.strip() else type(exc).__name__
    return "LLM_ERROR_GENERIC", tr("LLM_ERROR_GENERIC", detail=detail)

DEFAULT_CONVERSATION_TITLES = frozenset({
    "新建对话",
    "新對話",
    "New Chat",
    "新しいチャット",
    "未命名对话",
    "未命名對話",
    "Untitled",
})

DEFAULT_TITLE_BY_LOCALE = {
    "zh-CN": "新建对话",
    "zh-TW": "新對話",
    "en": "New Chat",
    "ja": "新しいチャット",
}

ANALYZE_PREFIX_BY_LOCALE = {
    "zh-CN": "分析",
    "zh-TW": "分析",
    "en": "Analyze",
    "ja": "分析",
}

TITLE_GENERATION_PROMPT = (
    "你是一个对话标题生成器。根据用户的第一句提问和助手的回答，"
    "为这段对话拟一个简短准确的标题。\n"
    "要求：\n"
    "1. 语言跟随用户提问的主要语言（若用户仅上传附件或无明确语种，则使用{language}）。\n"
    "2. 中文或日文控制在 6～18 个字以内，英文控制在 3～7 个词以内。\n"
    "3. 直接输出最终标题本身，严禁输出思考过程、引号、书名号、Markdown 格式、句末标点或“标题：”等任何前缀。\n\n"
    "用户提问：{user}\n\n助手回答（节选）：{assistant}\n\n标题："
)


def _strip_thinking_blocks(text: str) -> str:
    """Strip closed leading <think>...</think> blocks, orphaned ...</think>, and unclosed leading <think>... blocks."""
    if not text:
        return ""
    cleaned = re.sub(r"^(?:\s*<think>[\s\S]*?</think>\s*)+", "", str(text), flags=re.IGNORECASE).strip()
    if re.match(r"^\s*<think>", cleaned, flags=re.IGNORECASE) and "</think>" not in cleaned.lower():
        return ""
    if "</think>" in cleaned.lower() and not re.search(r"<think>", cleaned, flags=re.IGNORECASE):
        cleaned = re.split(r"</think>", cleaned, flags=re.IGNORECASE)[-1].strip()
    return cleaned


def _extract_clean_single_line(raw_text: str) -> str:
    """Extract a clean single-line summary snippet from raw user text or document content."""
    if not raw_text:
        return ""
    text = _strip_thinking_blocks(raw_text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"https?://\S+", "", text)
    without_fences = re.sub(r"```[\s\S]*?```|~~~[\s\S]*?~~~", "", text).strip()
    target = (
        without_fences
        if without_fences
        else re.sub(r"^(?:```|~~~)\w*\s*|(?:```|~~~)\s*$", "", text, flags=re.MULTILINE).strip()
    )

    for line in target.splitlines():
        clean_line = re.sub(r"^[\s#*>\-`•\d.、]+", "", line).strip()
        clean_line = re.sub(r"[*_`~]+", "", clean_line).strip()
        clean_line = re.sub(r"\s+", " ", clean_line)
        if clean_line:
            return clean_line
    return ""


def _build_initial_title(
    message: Optional[str],
    attachments: Optional[List[Any]] = None,
    parsed_docs: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build a clean initial fallback title from user message, pasted snippet, or attachments."""
    locale = get_locale()
    default_title = DEFAULT_TITLE_BY_LOCALE.get(locale, "新建对话")
    analyze_prefix = ANALYZE_PREFIX_BY_LOCALE.get(locale, "分析")

    candidate = _extract_clean_single_line(message or "")

    if not candidate and parsed_docs:
        first_doc = parsed_docs[0]
        doc_name = first_doc.get("name") or ""
        doc_text = first_doc.get("extracted_text") or ""
        if doc_name.startswith("pasted-snippet-") and doc_text:
            candidate = _extract_clean_single_line(doc_text)
        if not candidate and doc_name:
            candidate = f"{analyze_prefix}: {doc_name}"

    if not candidate and attachments:
        first_att = attachments[0]
        att_name = (
            getattr(first_att, "name", None)
            or (first_att.get("name") if isinstance(first_att, dict) else "")
            or ""
        )
        if att_name and not att_name.startswith("pasted-snippet-"):
            candidate = f"{analyze_prefix}: {att_name}"

    if not candidate:
        return default_title

    return (candidate[:30].rstrip() + "...") if len(candidate) > 30 else candidate


def _clean_generated_title(raw: str) -> str:
    """Sanitize and normalize raw LLM title output into a clean single-line title."""
    if not raw:
        return ""
    cleaned = _strip_thinking_blocks(str(raw))
    cleaned = sanitize_llm_output(cleaned).strip()
    if not cleaned:
        return ""

    cleaned = re.sub(r"^```\w*\s*|\s*```$", "", cleaned).strip()

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    if not lines:
        return ""

    preamble_pat = re.compile(
        r"^(?:好的|当然|没问题|为您|以下是|这是|根据|建议|Sure|Certainly|Here\s+is|Based\s+on).*[:：]?\s*$",
        re.IGNORECASE,
    )
    chosen_line = lines[0]
    if len(lines) > 1 and preamble_pat.match(chosen_line):
        for candidate in lines[1:]:
            if not preamble_pat.match(candidate):
                chosen_line = candidate
                break

    title = re.sub(r"^[\s#*>\-•]+", "", chosen_line).strip()
    title = re.sub(
        r"^(?:对话标题|会话标题|對話標題|會話標題|标题|標題|主题|主題|题目|題目|Conversation\s+Title|Title|Topic|Subject|件名|タイトル)\s*[:：\-—]\s*",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()

    title = re.sub(r"[*_`~]+", "", title).strip()
    title = (
        title.lstrip(" \t\r\n\"'“”‘’《「『【〔([(:：-—")
        .rstrip(" \t\r\n\"'“”‘’》」』】〕)]):：。，,.;；!！?？-—～~")
    )
    title = re.sub(r"\s+", " ", title).strip()

    if len(title) > 50:
        title = title[:50].rstrip(" \t\r\n\"'“”‘’《「『》」』。，,.;；:：-—")
    return title if len(title) >= 2 else ""


def _prepare_user_text_for_title(
    message: Optional[str],
    parsed_docs: Optional[List[Dict[str, Any]]] = None,
    parsed_images: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Prepare rich user context for title generation, including attachment names and extracted text."""
    parts: List[str] = []
    if message and message.strip():
        parts.append(message.strip())

    if parsed_docs:
        for doc in parsed_docs[:2]:
            doc_name = doc.get("name") or "file"
            doc_text = (doc.get("extracted_text") or "").strip()
            if doc_text:
                parts.append(f"[附件 {doc_name}]: {doc_text[:300]}")
            else:
                parts.append(f"[附件: {doc_name}]")

    if not parts and parsed_images:
        img_name = parsed_images[0].get("name") or "图片"
        parts.append(f"[上传图片: {img_name}]")

    return "\n".join(parts)[:500] if parts else "(附件)"


def _prepare_assistant_text_for_title(
    assistant_content: str,
    generated_images: Optional[List[Dict[str, Any]]] = None,
    generated_videos: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Prepare concise, readable assistant context for title generation (handling wordcards & media)."""
    clean_text = _strip_thinking_blocks(assistant_content)
    vocab_match = re.search(r"```(?:wordcard|word|vocab)\s*([\s\S]*?)```", clean_text, flags=re.IGNORECASE)
    if vocab_match:
        try:
            card_data = json.loads(vocab_match.group(1).strip())
            if isinstance(card_data, dict):
                word = card_data.get("word") or card_data.get("term") or ""
                meaning = (
                    card_data.get("meaning")
                    or card_data.get("translation")
                    or card_data.get("definition")
                    or ""
                )
                if word:
                    return f"词汇解析：{word} {meaning}".strip()
        except Exception:
            pass

    if not clean_text and generated_images:
        img_prompt = generated_images[0].get("prompt") or ""
        if img_prompt:
            return f"[已生成图片: {img_prompt}]"
    if not clean_text and generated_videos:
        vid_prompt = generated_videos[0].get("prompt") or ""
        if vid_prompt:
            return f"[已生成视频: {vid_prompt}]"

    return clean_text[:500] if clean_text else assistant_content[:500]


async def _generate_conversation_title(
    user_text: str,
    assistant_text: str,
    model: str,
    provider_name: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> str:
    """Generate a short conversation title via non-streaming ``complete`` (uses explicit ``provider_name``)."""
    provider = get_llm_provider(
        provider=provider_name, model=model, api_key=api_key, base_url=base_url
    )
    prompt = TITLE_GENERATION_PROMPT.format(
        language=language_name(get_locale()),
        user=(user_text or "")[:500],
        assistant=(assistant_text or "")[:500],
    )
    messages = [{"role": "user", "content": prompt}]

    extra_kwargs: Dict[str, Any] = {}
    if any(k in (model or "").lower() for k in ("o1", "o3", "o4")):
        extra_kwargs["reasoning_effort"] = "low"

    try:
        raw = await provider.complete(
            messages=messages,
            model=model,
            temperature=0.2,
            max_tokens=800,
            **extra_kwargs,
        )
        title = _clean_generated_title(raw)
        if title:
            return title
    except Exception as primary_err:
        logger.warning("Primary title generation call failed for model %s: %s", model, primary_err)

    # Fallback retry for OpenRouter when a specific free/reasoning model rate-limits or exhausts tokens in <think>
    if (provider_name or "").lower() == "openrouter" and model != "openrouter/free":
        try:
            raw_fallback = await provider.complete(
                messages=messages,
                model="openrouter/free",
                temperature=0.2,
                max_tokens=800,
            )
            title = _clean_generated_title(raw_fallback)
            if title:
                return title
        except Exception as fallback_err:
            logger.debug("OpenRouter fallback title generation failed: %s", fallback_err)

    return ""


FOLLOWUP_SUGGESTIONS_PROMPT = (
    "你是一个对话追问建议助手。基于用户的提问和助手的最新回答，从用户的视角推荐 3 个简短、自然、最可能想要继续追问的高价值后续问题。\n"
    "要求：\n"
    "1. 严格输出 3 行，每行一个问题。\n"
    "2. 每个问题控制在 15 个字以内，口吻自然，直截了当。\n"
    "3. 不要任何数字编号、连字符、破折号或多余的解释文字。\n\n"
    "用户提问：{user}\n\n助手回答（节选）：{assistant}\n\n后续追问："
)


async def _generate_followup_suggestions(
    user_text: str,
    assistant_text: str,
    model: str,
    provider_name: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> List[str]:
    """Ask the model for 3 concise follow-up prompt chips, just like ChatGPT."""
    try:
        provider = get_llm_provider(
            provider=provider_name, model=model, api_key=api_key, base_url=base_url
        )
        prompt = FOLLOWUP_SUGGESTIONS_PROMPT.format(
            user=(user_text or "")[:400],
            assistant=(assistant_text or "")[:600],
        )
        raw = await provider.complete(
            messages=[{"role": "user", "content": prompt}],
            model=model,
            temperature=0.7,
            max_tokens=500,
        )
        if not raw:
            return []
        clean_raw = _strip_thinking_blocks(str(raw))
        lines = [
            line.strip().lstrip("1234567890.、 -*•")
            for line in clean_raw.splitlines()
            if line.strip() and not line.strip().startswith(("#", "注", "建议", "好的"))
        ]
        return [l[:25] for l in lines if 2 <= len(l) <= 30][:3]
    except Exception as e:
        logger.warning("Failed to generate follow-up suggestions: %s", e)
        return []


def _resolve_image_to_data_url(
    image_id: Optional[str] = None,
    rel_path: Optional[str] = None,
    ext: Optional[str] = None
) -> Optional[str]:
    """Given an image id or relative path from media storage, return data:image/...;base64,..."""
    try:
        target_path = None
        if rel_path:
            target_path = media_storage.resolve(rel_path)
        elif image_id and media_storage.is_valid_image_id(image_id):
            matches = list(media_storage.root.glob(f"images/*/*/{image_id}.*"))
            if matches:
                target_path = matches[0]

        if target_path and target_path.is_file():
            raw_bytes = target_path.read_bytes()
            sniffed_ext = ext or media_storage.sniff_ext(raw_bytes, target_path.suffix.lstrip("."))
            mime = "image/jpeg" if sniffed_ext in ("jpg", "jpeg") else f"image/{sniffed_ext}"
            b64 = base64.b64encode(raw_bytes).decode("utf-8")
            return f"data:{mime};base64,{b64}"
    except Exception as e:
        logger.warning("Failed to resolve image to data URL: %s", e)
    return None


LEAK_TRIGGERS = [
    "<|tool_call",
    "<|tool_calls",
    "<|plugin",
    "<|action",
    "<tool_call",
    "<tool_calls",
    "<function_call",
    "<invoke",
    "<code_interpreter",
    "[SEARCH:",
    "[ACTION:",
    "[TOOL:",
    "[google(",
    "[search(",
    "<call>",
    "<call ",
    "<call\n",
    "<action>",
    "<action ",
    "<action\n",
    "<tool>",
    "<tool ",
    "<tool\n",
    "<func>",
    "<func ",
    "<func\n",
    "User Safety:",
    "Response Safety:",
    "Input Safety:",
    "Output Safety:",
    "Thus both are safe",
    "Thus all are safe",
    "We must output exactly that format",
    "\nUser:",
    "\nHuman:"
]

LEAK_CLOSING = [
    "<|tool_call_end|>",
    "<|tool_calls_end|>",
    "<|im_end|>",
    "</tool_call>",
    "</tool_calls>",
    "</tool>",
    "</function_call>",
    "</function>",
    "</action>",
    "</invoke>",
    "</call>",
    "</code_interpreter>",
    "</plugin>"
]


_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")


def _url_path_for_match(url: str) -> str:
    """Return a decoded path for comparing two URLs without being confused by %XX encoding."""
    try:
        return urllib.parse.unquote(urllib.parse.urlsplit(url).path or "")
    except Exception:
        return ""


def _has_degenerate_repetition(value: str) -> bool:
    """Detect the repetition loop that long URL generation sometimes falls into.

    Catches both a single character repeated 16+ times and a short encoded
    sequence (such as ``%E6%96%AF``) repeated many times. Legitimate URLs almost
    never contain either pattern at this density.
    """
    if not value:
        return False
    if re.search(r"(.)\1{15,}", value):
        return True
    if re.search(r"(.{2,20})\1{7,}", value):
        return True
    return False


def _repair_markdown_links(
    text: str, search_results: Optional[List[Dict[str, Any]]] = None
) -> str:
    """Map degenerate/hallucinated Markdown link URLs back to closest real search result, or strip to label."""
    if not text or not search_results:
        return text

    known_urls = [
        str(item.get("url") or "").strip()
        for item in search_results
        if isinstance(item, dict) and str(item.get("url") or "").strip()
    ]
    if not known_urls:
        return text

    known_norm = {url.rstrip("/").lower(): url for url in known_urls}

    def _replace(match: re.Match) -> str:
        label = match.group(1)
        raw_url = match.group(2).strip()

        # Exact URL from the search result: nothing to repair.
        if raw_url.rstrip("/").lower() in known_norm:
            return match.group(0)

        decoded_url = _url_path_for_match(raw_url)
        if not (_has_degenerate_repetition(raw_url) or _has_degenerate_repetition(decoded_url)):
            return match.group(0)

        try:
            parsed = urllib.parse.urlsplit(raw_url)
        except Exception:
            return f"[{label}]"

        candidates = []
        for known_url in known_urls:
            try:
                known_parsed = urllib.parse.urlsplit(known_url)
            except Exception:
                continue
            if known_parsed.netloc.lower() != parsed.netloc.lower():
                continue
            known_path = _url_path_for_match(known_url)
            current_path = _url_path_for_match(raw_url)
            prefix_len = 0
            for a, b in zip(current_path, known_path):
                if a != b:
                    break
                prefix_len += 1
            if prefix_len >= 20:
                candidates.append((prefix_len, known_url))

        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return f"[{label}]({candidates[0][1]})"

        # If there is only one known URL for this host, prefer it over a dead link.
        host_matches = []
        for known_url in known_urls:
            try:
                if urllib.parse.urlsplit(known_url).netloc.lower() == parsed.netloc.lower():
                    host_matches.append(known_url)
            except Exception:
                continue
        if len(host_matches) == 1:
            return f"[{label}]({host_matches[0]})"

        return f"[{label}]"

    return _MARKDOWN_LINK_RE.sub(_replace, text)


def sanitize_llm_output(
    text: str, search_results: Optional[List[Dict[str, Any]]] = None
) -> str:
    """Sanitize LLM output (leaked tool/scratchpad tags, role bleeding, degenerate URLs) while preserving code blocks."""
    if not text:
        return ""

    # 0. Protect fenced code blocks (``` or ~~~), unclosed code blocks, and inline code (`...`)
    code_blocks: List[str] = []
    def _save_code_block(match: re.Match) -> str:
        code_blocks.append(match.group(0))
        return f"__APIAPIA_CODE_BLOCK_{len(code_blocks) - 1}__"

    protected = re.sub(
        r"(```[\s\S]*?```|~~~[\s\S]*?~~~|```[^\n]*(?:\n[\s\S]*)?$|~~~[^\n]*(?:\n[\s\S]*)?$|`[^`\n]+`)",
        _save_code_block,
        text
    )
    cleaned = protected

    # 1. Strip raw tool/function call containers and dangling arguments (without destructive |$)
    cleaned = re.sub(
        r'<(tool(?:_call|_calls)?|func(?:tion)?(?:_call)?|action|invoke|plugin_call|code_interpreter|call)\b[^>]*>[\s\S]*?<\/\1\s*>',
        '',
        cleaned,
        flags=re.IGNORECASE
    )
    cleaned = re.sub(
        r'<\/?(?:tool_call|tool_calls|function_call|plugin_call|code_interpreter)\b[^>\n]*>',
        '',
        cleaned,
        flags=re.IGNORECASE
    )
    cleaned = re.sub(r'<\|(?:tool(?:_call|_calls)?_start|action_start|plugin_start)\|?>[\s\S]*?(?:<\|(?:tool(?:_call|_calls)?_end|action_end|plugin_end)\|?>)', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'<\/?(?:arg_key|arg_value|parameter|parameters|arguments)\b[^>\n]*>', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\[(?:ACTION|SEARCH|TOOL|CALL|OBSERVATION|google|search):\s*[^\]]+\]', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\[(?:google|search)\([^\]]*\)\]', '', cleaned, flags=re.IGNORECASE)

    # 2. Strip ReAct-style leftover traces if present without execution (scoped to avoid removing real text containing Action/Observation)
    cleaned = re.sub(r'\n\s*Action:\s*[\w_]+(?:\s*\n\s*Action Input:\s*\{[\s\S]*?\})?(?:\s*\n\s*Observation:\s*[\s\S]*?(?=\n\s*(?:Thought|Final Answer|Action):|$))?', '', cleaned, flags=re.IGNORECASE)

    # 3. Strip Guardrail / Moderation classifier output (single-line scoped so normal prose is not wiped)
    cleaned = re.sub(
        r'(?:Thus (?:both|all) are safe|We must output exactly that format)[^\n]*(?:\n|$)',
        '',
        cleaned,
        flags=re.IGNORECASE
    )
    cleaned = re.sub(
        r'(?:(?:User|Input|Prompt|Response|Output|Assistant)\s*(?:Safety|Moderation|Guard|Risk|Category|Harm)\s*[:=]\s*\w+[\s\n\r]*)+',
        '',
        cleaned,
        flags=re.IGNORECASE
    )

    # 4. Strip turn hallucination (model simulating subsequent User:/Human: turns at the end)
    cleaned = re.sub(r'\n+\s*(?:(?:User|Human|System)\s*:[^\n]+[\s\n\r]*)+$', '', cleaned, flags=re.IGNORECASE)

    # 5. Strip stray internal scratchpad / reflection tags
    cleaned = re.sub(r'<\/?(?:scratchpad|internal|reflection|antThinking)>', '', cleaned, flags=re.IGNORECASE)

    # 5.1 Repair hallucinated/repetitive URLs in Markdown citations. Code blocks
    # are still placeholders here, so programming samples are never rewritten.
    cleaned = _repair_markdown_links(cleaned, search_results)

    # 6. Restore preserved code blocks
    for idx, block in enumerate(code_blocks):
        cleaned = cleaned.replace(f"__APIAPIA_CODE_BLOCK_{idx}__", block)
        cleaned = cleaned.replace(f"__CODE_BLOCK_PLACEHOLDER_{idx}__", block)

    # Clean up any leftover unresolvable placeholders
    cleaned = re.sub(r'__(?:CODE_BLOCK_PLACEHOLDER|APIAPIA_CODE_BLOCK)_\d+__', '', cleaned)

    return cleaned.strip()


@router.post("")
async def chat_stream(
    chat_req: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Core Chat Endpoint with SSE streaming, decoupled LLM adapter, and Mem0 long-term memory retrieval.
    """
    user_id = current_user.id

    # 1. Fetch User Settings & System Prompt Override
    settings_stmt = select(UserSetting).where(UserSetting.user_id == user_id)
    user_settings = (await db.execute(settings_stmt)).scalar_one_or_none()

    base_system_prompt = chat_req.system_prompt_override or (
        user_settings.system_prompt if user_settings else "你是一个智能、真诚、有洞察力的个人智能助理。"
    )
    model_to_use = chat_req.model or (user_settings.effective_default_model if user_settings else app_settings.DEFAULT_MODEL)
    temperature = chat_req.temperature if chat_req.temperature is not None else (user_settings.temperature if user_settings else 0.7)
    # For single-turn tasks (e.g. translation, vocab tutor), memory should be disabled
    # by default unless the caller explicitly sets memory_enabled=True.
    if getattr(chat_req, "single_turn_mode", False):
        use_memory = bool(chat_req.memory_enabled) if chat_req.memory_enabled is not None else False
    else:
        use_memory = chat_req.memory_enabled if chat_req.memory_enabled is not None else (user_settings.memory_enabled if user_settings else True)
    memory_score_thresh = chat_req.memory_score_threshold if chat_req.memory_score_threshold is not None else 0.35
    selected_image_model = user_settings.image_model if user_settings else None
    selected_video_model = user_settings.video_model if user_settings else None

    provider_name = (chat_req.provider or "").strip() or detect_provider(model_to_use)

    # Validate model permission (trial users can only use free models)
    if not check_user_can_use_model(current_user, model_to_use):
        raise ApiError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="TRIAL_CHAT_MODEL_FORBIDDEN",
        )

    # Billable side features (AI image and video generation) permissions
    is_full_access = has_full_model_access(current_user)
    image_gen_free_only = not is_full_access

    # 体验用户禁止使用视频生成功能
    if not is_full_access and getattr(chat_req, "video_gen_mode", False):
        raise ApiError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="TRIAL_VIDEO_GEN_FORBIDDEN",
        )

    # 2. Parse Attachments (Images & Documents/PDFs) with Untrusted XML Shielding
    parsed_images = []
    parsed_docs = []
    if chat_req.attachments:
        for att in chat_req.attachments:
            parsed = parse_attachment(att.name, att.mime_type or "", att.data_url)
            if parsed["type"] == "image":
                parsed_images.append(parsed)
            else:
                parsed_docs.append(parsed)

    # 2.1 Automatically detect and download remote files/URLs in message
    if chat_req.message:
        detected_urls = extract_urls(chat_req.message)
        for u in detected_urls[:3]:
            try:
                parsed_res = await fetch_and_parse_url(u)
                if parsed_res:
                    if parsed_res["type"] == "image":
                        parsed_images.append(parsed_res)
                    else:
                        parsed_docs.append(parsed_res)
            except Exception as e:
                logger.warning("Failed to auto-fetch remote file from URL %s: %s", u, e)

    # 3. Fetch or create conversation
    conversation = None
    if chat_req.conversation_id:
        stmt = select(Conversation).where(
            Conversation.id == chat_req.conversation_id,
            Conversation.user_id == user_id,
            Conversation.is_deleted == False
        )
        conversation = (await db.execute(stmt)).scalar_one_or_none()
        if not conversation:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="CONVERSATION_NOT_FOUND_OR_DENIED",
            )
        if chat_req.model and chat_req.model != conversation.model:
            conversation.model = chat_req.model
        conversation.updated_at = datetime.now(timezone.utc)
        await db.commit()
        is_first_turn = False
    else:
        # Create new conversation with clean initial title derived from user input or attachments
        conv_title = _build_initial_title(chat_req.message, chat_req.attachments, parsed_docs)
        conversation = Conversation(
            user_id=user_id,
            title=conv_title,
            model=model_to_use
        )
        db.add(conversation)
        await db.commit()
        await db.refresh(conversation)
        is_first_turn = True

    conv_id = conversation.id
    should_generate_title = is_first_turn or (
        (conversation.title or "").strip() in DEFAULT_CONVERSATION_TITLES
    )

    # Assemble prompt text for LLM (including quoted reply & safe untrusted document text)
    user_text_parts = []
    if chat_req.quoted_content:
        user_text_parts.append(
            assemble_quoted_reply_prompt(chat_req.quoted_content, chat_req.quoted_message_id)
        )

    if chat_req.message and chat_req.message.strip():
        user_text_parts.append(chat_req.message.strip())

    if parsed_docs:
        for doc in parsed_docs:
            safe_doc_content = sanitize_untrusted_content(
                doc.get('extracted_text', ''),
                source_type="document",
                source_name=doc.get('name', 'file')
            )
            user_text_parts.append(f"\n\n{safe_doc_content}")

    full_user_text = "\n".join(user_text_parts) if user_text_parts else (chat_req.message or "")

    # 4. Fetch recent conversation messages using Token-Budget Sliding Window
    # When single_turn_mode is True (e.g., translation / vocab tutor), skip history context entirely
    single_turn_mode = getattr(chat_req, "single_turn_mode", False)
    regen_message_id = getattr(chat_req, "regenerate_message_id", None)
    # Tree-aware branch message resolution
    target_parent_id = getattr(chat_req, "parent_message_id", None)
    # Always initialised: these are referenced later even when no history is loaded,
    # so that single-turn requests never raise UnboundLocalError.
    regen_old_asst = None
    regen_user_msg = None
    recent_msgs = []
    all_conv_msgs = []
    context_truncated = False
    dropped_messages_count = 0

    # A regeneration request must still be resolved to its original user message even
    # in single-turn mode, otherwise the same question is inserted a second time and
    # the new answer does not fork from the regenerated one.
    if not single_turn_mode or regen_message_id:
        all_conv_msgs = (await db.execute(
            select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at.asc())
        )).scalars().all()

        msg_map = {m.id: m for m in all_conv_msgs} if all_conv_msgs else {}
        regen_old_asst = msg_map.get(regen_message_id) if regen_message_id else None
        regen_user_msg = msg_map.get(regen_old_asst.parent_id) if (regen_old_asst and regen_old_asst.parent_id) else None

        if regen_user_msg:
            target_parent_id = regen_user_msg.parent_id

        # If this conversation has never had a valid assistant response (e.g. turn 1 errored/aborted),
        # or if the user is regenerating/editing the root turn of a 1-turn conversation, trigger title generation.
        has_prior_valid_assistant = any(
            m.role == "assistant"
            and (not regen_old_asst or m.id != regen_old_asst.id)
            and getattr(m, "finish_reason", "stop") not in ("error", "abort")
            and not (m.content or "").startswith("**❌ 模型调用失败")
            for m in all_conv_msgs
        )
        if not has_prior_valid_assistant:
            should_generate_title = True

        if not single_turn_mode:
            walk_start_id = target_parent_id
            if not walk_start_id and all_conv_msgs and not (regen_user_msg and regen_user_msg.parent_id is None):
                walk_start_id = all_conv_msgs[-1].id

            if walk_start_id and all_conv_msgs:
                branch_chain = []
                curr = walk_start_id
                visited = set()
                while curr and curr in msg_map and curr not in visited:
                    visited.add(curr)
                    node = msg_map[curr]
                    branch_chain.append(node)
                    curr = getattr(node, "parent_id", None)
                chronological_raw_msgs = list(reversed(branch_chain)) if branch_chain else []
            else:
                chronological_raw_msgs = []

            model_ctx_len = get_model_context_length(model_to_use)
            history_budget = min(max(int(model_ctx_len * 0.6), 4096), 65536) if model_ctx_len else 24576
            recent_msgs, dropped_messages_count, _ = truncate_conversation_history_with_stats(
                chronological_raw_msgs,
                max_tokens=history_budget,
            )
            context_truncated = dropped_messages_count > 0

    # 5. Retrieve relevant long-term memories if enabled (with score threshold & contextual enrichment)
    retrieved_memories = []
    memory_context_str = ""
    if use_memory:
        clean_mem_msg = re.sub(r"https?://[^\s<>\"'()]+", "", chat_req.message or "").strip()
        base_query = clean_mem_msg if clean_mem_msg else (parsed_docs[0]['name'] if parsed_docs else "")
        if base_query and should_retrieve_memories(base_query):
            # Enrich query with preceding turn context if user input is short or uses pronouns
            mem_query = enrich_query_with_conversation_context(base_query, recent_msgs)
            retrieved_memories, memory_context_str = await asyncio.to_thread(
                retrieve_relevant_memories,
                user_id=user_id,
                query=mem_query,
                limit=5,
                score_threshold=memory_score_thresh,
            )

    # 5.1 本地确定性事实核验（数字比大小、字符清点、算术与日期天数差）
    deterministic_context_str = evaluate_deterministic_context(full_user_text)

    # 6. Assemble messages payload for LLM Adapter (时基、确定性核验事实、防翻车规则、记忆、检索与排版规则)
    messages_payload = []
    custom_about = getattr(user_settings, "custom_instructions_about_user", None) if user_settings else None
    custom_style = getattr(user_settings, "custom_instructions_response_style", None) if user_settings else None
    combined_system_content = build_system_prompt(
        base_prompt=base_system_prompt,
        memory_context=memory_context_str,
        deterministic_context=deterministic_context_str,
        custom_about_user=custom_about,
        custom_response_style=custom_style,
    )
    messages_payload.append({"role": "system", "content": combined_system_content})

    # Rehydrate up to the latest 3 historical user images and any uploaded document texts so models retain multi-turn context
    rehydrated_images_by_msg_key: Dict[Any, List[str]] = {}
    rehydrated_docs_by_msg_key: Dict[Any, List[Dict[str, str]]] = {}
    images_budget = 3

    for msg in reversed(recent_msgs):
        if msg.role != "user":
            continue

        msg_imgs: List[str] = []
        msg_docs: List[Dict[str, str]] = []
        if getattr(msg, "user_attachments", None):
            try:
                atts = json.loads(msg.user_attachments)
                if isinstance(atts, list):
                    for att in atts:
                        if isinstance(att, dict):
                            att_type = att.get("type", "image")
                            if att_type == "document" and att.get("text"):
                                msg_docs.append({
                                    "name": att.get("name") or "file",
                                    "text": att.get("text", "")
                                })
                            elif att_type != "document" and images_budget > 0:
                                d_url = _resolve_image_to_data_url(
                                    image_id=att.get("id"),
                                    rel_path=att.get("path"),
                                    ext=att.get("ext")
                                )
                                if d_url:
                                    msg_imgs.append(d_url)
                                    images_budget -= 1
            except Exception as parse_err:
                logger.warning("Failed to parse user_attachments for msg %s: %s", getattr(msg, "id", None), parse_err)

        if not msg_imgs and images_budget > 0 and msg.content and "/api/media/images/" in msg.content:
            found_ids = re.findall(r"/api/media/images/([0-9a-f]{32})", msg.content)
            for fid in found_ids:
                if images_budget <= 0:
                    break
                d_url = _resolve_image_to_data_url(image_id=fid)
                if d_url and d_url not in msg_imgs:
                    msg_imgs.append(d_url)
                    images_budget -= 1

        key = getattr(msg, "id", None) or id(msg)
        if msg_imgs:
            rehydrated_images_by_msg_key[key] = msg_imgs
        if msg_docs:
            rehydrated_docs_by_msg_key[key] = msg_docs

    for msg in recent_msgs:
        # Skip failed assistant responses to prevent LLM error hallucination
        finish_reason = getattr(msg, "finish_reason", None)
        cleaned_content = msg.content or ""
        if finish_reason == "error" or cleaned_content.startswith("**❌ 模型调用失败"):
            continue

        # Strip historical <think>...</think> blocks to avoid polluting context and blowing token budgets
        if "<think>" in cleaned_content:
            cleaned_content = _strip_thinking_blocks(cleaned_content)

        # Clean markdown image tags from text representation to avoid confusing the model with unreachable URLs
        cleaned_content = re.sub(r"!\[([^\]]*)\]\(data:image\/[^;]+;base64,[^)]+\)", r"[附图: \1]", cleaned_content)
        cleaned_content = re.sub(r"!\[([^\]]*)\]\(/api/media/images/[0-9a-f]{32}\)", r"[附图: \1]", cleaned_content).strip()

        key = getattr(msg, "id", None) or id(msg)
        hist_images = rehydrated_images_by_msg_key.get(key, [])
        hist_docs = rehydrated_docs_by_msg_key.get(key, [])

        # Rehydrate document contents safely into the message text if present in history
        if hist_docs and msg.role == "user":
            doc_append_texts = []
            for doc in hist_docs:
                # Avoid re-injecting if already present in content for any reason
                if doc["name"] not in cleaned_content and "untrusted_document" not in cleaned_content:
                    safe_doc = sanitize_untrusted_content(
                        doc["text"][:6000],  # Cap to match sliding window budget (~3000 tokens)
                        source_type="document",
                        source_name=doc["name"]
                    )
                    doc_append_texts.append(f"\n\n{safe_doc}")
            if doc_append_texts:
                cleaned_content = (cleaned_content + "".join(doc_append_texts)).strip()

        if hist_images and msg.role == "user":
            user_parts: List[Dict[str, Any]] = [
                {"type": "text", "text": cleaned_content or "[用户历史附图]"}
            ]
            for img_data_url in hist_images:
                user_parts.append({
                    "type": "image_url",
                    "image_url": {"url": img_data_url}
                })
            messages_payload.append({"role": msg.role, "content": user_parts})
        else:
            if cleaned_content:
                messages_payload.append({"role": msg.role, "content": cleaned_content})

    safe_user_text = (full_user_text or "").strip() or (chat_req.message or "").strip()
    if parsed_images:
        user_content: List[Dict[str, Any]] = [
            {"type": "text", "text": safe_user_text or "请分析此图片。"}
        ]
        for img in parsed_images:
            user_content.append({
                "type": "image_url",
                "image_url": {"url": img["data_url"]}
            })
        messages_payload.append({"role": "user", "content": user_content})
    else:
        messages_payload.append({"role": "user", "content": safe_user_text or "请继续"})

    # 7. Save current user message to DB
    user_created_at = datetime.now(timezone.utc)
    user_tokens = estimate_token_count(full_user_text) + len(parsed_images) * 800

    saved_content_parts = []
    if chat_req.message and chat_req.message.strip():
        saved_content_parts.append(chat_req.message.strip())
    for doc in parsed_docs:
        saved_content_parts.append(f"📄 **[附件文件: {doc['name']}]**")

    # Uploaded images are written to MEDIA_DIR and recorded by id; `content` keeps
    # only an /api/media/images/{id} reference.
    stored_attachments = []
    for doc in parsed_docs:
        extracted = doc.get("extracted_text", "")
        if extracted:
            # Store up to 20,000 characters per document in attachment record for multi-turn rehydration
            stored_attachments.append({
                "type": "document",
                "name": doc.get("name") or "file",
                "mime_type": doc.get("mime_type") or "text/plain",
                "text": extracted[:20000]
            })

    uploaded_image_ids: List[str] = []
    for img in parsed_images:
        stored = store_uploaded_image(img["data_url"], img.get("name") or "图片")
        if stored:
            stored_attachments.append(stored)
            if stored.get("id"):
                uploaded_image_ids.append(stored["id"])
            saved_content_parts.append(
                f"![{stored['name']}]({MEDIA_IMAGE_PATH_PREFIX}{stored['id']})"
            )
        else:
            saved_content_parts.append(f"![{img['name']}]({img['data_url']})")
    saved_user_content = "\n\n".join(saved_content_parts) if saved_content_parts else (chat_req.message or "附件")

    if regen_user_msg:
        user_msg_record = regen_user_msg
        effective_user_parent_id = user_msg_record.parent_id
    else:
        effective_user_parent_id = getattr(chat_req, "parent_message_id", None)
        if effective_user_parent_id:
            if all_conv_msgs:
                if not any(m.id == effective_user_parent_id for m in all_conv_msgs):
                    effective_user_parent_id = (
                        getattr(recent_msgs[-1], "id", None)
                        if recent_msgs
                        else getattr(all_conv_msgs[-1], "id", None)
                    )
            else:
                parent_rec = await db.get(Message, effective_user_parent_id)
                if not parent_rec or parent_rec.conversation_id != conv_id:
                    effective_user_parent_id = None
        if not effective_user_parent_id and recent_msgs:
            effective_user_parent_id = getattr(recent_msgs[-1], "id", None)

        user_msg_record = Message(
            conversation_id=conv_id,
            role="user",
            content=saved_user_content,
            model=(model_to_use[:100] if model_to_use else None),
            prompt_tokens=user_tokens,
            parent_id=effective_user_parent_id,
            user_attachments=json.dumps(stored_attachments, ensure_ascii=False) if stored_attachments else None,
            created_at=user_created_at
        )
        db.add(user_msg_record)
        await db.flush()
        for img_id in uploaded_image_ids:
            db.add(MediaAsset(
                id=img_id,
                user_id=user_id,
                conversation_id=conv_id,
                message_id=user_msg_record.id,
                kind="image",
            ))

    # If editing/regenerating the root turn in a 1-turn conversation, also refresh the title
    if not single_turn_mode and effective_user_parent_id is None and len(all_conv_msgs) <= 2:
        should_generate_title = True

    conv_rec = await db.get(Conversation, conv_id)
    initial_conv_title = ""
    if conv_rec:
        conv_rec.last_message_at = user_created_at
        if (conv_rec.title or "").strip() in DEFAULT_CONVERSATION_TITLES:
            conv_rec.title = _build_initial_title(chat_req.message, chat_req.attachments, parsed_docs)
        initial_conv_title = (conv_rec.title or "").strip()

    await db.commit()
    # Explicitly release the db connection back to the pool before starting
    # the long-running streaming response, avoiding connection pool starvation.
    await db.close()

    # 7. SSE Streaming generator with FULL error capture
    async def sse_event_stream() -> AsyncGenerator[str, None]:
        nonlocal messages_payload
        full_assistant_reply = []
        was_cancelled = False
        start_time = time.time()
        first_token_time = None
        provider = None
        token_iter = None
        next_token_task = None

        stream_window = ""
        suppressed = False
        in_thinking = False
        has_seen_thinking = False
        has_emitted_body_text = False
        thinking_start_time = None
        thinking_end_time = None
        suppress_buf = ""

        search_results = []
        search_answer: Optional[str] = None
        generated_images = []
        generated_videos = []
        tool_invocations = []
        search_mode = (
            chat_req.web_search_mode
            or (user_settings.web_search_mode if user_settings else None)
            or "auto"
        )
        need_search = False
        search_query = ""
        search_queries: List[str] = []
        search_topic = "general"
        search_time_range = None
        need_image_gen, img_prompt, img_size = should_generate_image(chat_req.message)
        need_video_gen, video_prompt, video_ratio = should_generate_video(chat_req.message)

        # Explicit button toggle overrides / forces image or video generation
        if getattr(chat_req, "image_gen_mode", False):
            need_image_gen = True
            need_video_gen = False
            if not img_prompt:
                img_prompt = (chat_req.message or "").strip()
            if not img_size:
                img_size = "1024x1024"
        elif getattr(chat_req, "video_gen_mode", False):
            need_video_gen = True
            need_image_gen = False
            if not video_prompt:
                video_prompt = (chat_req.message or "").strip()
            # If user message specifies aspect ratio, keep it, else default 16:9
            if not video_ratio:
                video_ratio = "16:9"

        # If both match, let video take precedence if it explicitly mentioned video/短视频
        if need_video_gen and need_image_gen:
            need_image_gen = False
        finish_reason = "stop"  # 'stop' | 'abort' | 'error'
        error_text: Optional[str] = None
        yield_allowed = True
        agent_tool_ctx: Optional[ToolContext] = None
        agent_run_result: Optional[AgentRunResult] = None
        use_agent_loop = bool(
            app_settings.AGENT_LOOP_ENABLED
            and not single_turn_mode
            and not need_image_gen
            and not need_video_gen
            and (
                browser_manager.is_enabled()
                or search_mode != "off"
                or app_settings.TASK_SCHEDULER_ENABLED
            )
        )

        try:
            # 0a. Immediately emit initial metadata chunk so the frontend binds conversation_id
            # and user_message_id right away (even if the user clicks Stop during search/thinking).
            initial_meta_chunk = {
                "type": "meta",
                "conversation_id": conv_id,
                "user_message_id": user_msg_record.id,
                "parent_id": effective_user_parent_id,
                "model": model_to_use,
                "retrieved_memories": retrieved_memories,
                "created_at": user_created_at.isoformat(),
            }
            yield f"data: {json.dumps(initial_meta_chunk, ensure_ascii=False, default=str)}\n\n"

            # 0. Intelligent web search decision & context-aware query generation (ChatGPT style).
            # When the native tool-calling Agent Loop is active in "auto" search mode, let the
            # primary model decide whether to call web_search / browser_* tools directly.
            if search_mode == "on" or (search_mode != "off" and not use_agent_loop):
                need_search, search_query, search_queries, search_topic, search_time_range = await evaluate_and_generate_search_query(
                    user_message=chat_req.message or "",
                    recent_messages=recent_msgs,
                    mode=search_mode,
                    model=model_to_use,
                    provider=provider_name,
                )

            # 1. Check and execute AI Image Generation if requested
            if need_image_gen and img_prompt:
                tool_call_id = f"img_{int(time.time() * 1000)}"
                logger.info("Executing image generation for prompt: '%s' (size=%s)", img_prompt, img_size)
                yield f"data: {json.dumps({'type': 'tool_call', 'toolCallId': tool_call_id, 'toolName': 'image_generation', 'args': {'prompt': img_prompt, 'size': img_size}}, ensure_ascii=False)}\n\n"
                tool_invocations.append({
                    "toolCallId": tool_call_id,
                    "toolName": "image_generation",
                    "args": {"prompt": img_prompt, "size": img_size},
                    "state": "call",
                })

                try:
                    img_res = await image_gen_service.generate(
                        img_prompt,
                        size=img_size,
                        model=selected_image_model,
                        free_only=image_gen_free_only,
                    )
                    img_url = img_res["url"]
                    img_provider = img_res.get("provider", "AI生图")
                    img_model = img_res.get("model", "unknown")

                    stored_meta = None
                    try:
                        stored_meta = await store_generated_image(
                            url=img_url,
                            prompt=img_prompt,
                            provider=img_provider,
                            model=img_model,
                        )
                    except Exception as se:
                        logger.warning("Failed to persist generated image: %s", se)

                    image_id = stored_meta.get("id") if stored_meta else None
                    if image_id:
                        generated_images.append(stored_meta)
                    yield f"data: {json.dumps({'type': 'image_result', 'toolCallId': tool_call_id, 'imageId': image_id, 'url': img_url, 'prompt': img_prompt, 'provider': img_provider, 'model': img_model}, ensure_ascii=False)}\n\n"
                    yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': tool_call_id, 'result': {'prompt': img_prompt, 'model': img_model, 'provider': img_provider}}, ensure_ascii=False)}\n\n"
                    if tool_invocations:
                        tool_invocations[-1]["state"] = "result"
                        tool_invocations[-1]["result"] = {"prompt": img_prompt, "model": img_model, "provider": img_provider}

                    # Provide system context about generated image so LLM can explain or converse about it
                    img_context_hint = f"\n\n【🎨 AI生图系统通知】已成功生成画作（提示词: {img_prompt}，引擎: {img_provider} · {img_model}）。图片已由前端卡片渲染。请针对用户的原始输入进行自然、得体的说明或继续完成用户要求的故事/文案等要求。"
                    append_system_context(messages_payload, img_context_hint)

                except Exception as ie:
                    logger.warning("Image generation service failed: %s", str(ie))
                    yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': tool_call_id, 'result': {'error': str(ie)}}, ensure_ascii=False)}\n\n"
                    if tool_invocations:
                        tool_invocations[-1]["state"] = "result"
                        tool_invocations[-1]["result"] = {"error": str(ie)}
                    err_hint = f"\n\n【🎨 AI生图失败提示】生图失败: {str(ie)}。请在回答中向用户说明原因并给出建议。"
                    append_system_context(messages_payload, err_hint)

            # 1.5 Check and execute AI Video Generation if requested
            if need_video_gen and video_prompt:
                if not is_full_access:
                    tool_call_id = f"vid_{int(time.time() * 1000)}"
                    yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': tool_call_id, 'result': {'error': '体验模式账号暂不支持使用视频生成功能'}}, ensure_ascii=False)}\n\n"
                    vid_err_hint = "\n\n【🎬 AI视频生成提示】当前账号处于体验模式，暂不支持使用 AI 视频生成功能。请向用户委婉说明该权限需联系管理员开通。"
                    append_system_context(messages_payload, vid_err_hint)
                else:
                    tool_call_id = f"vid_{int(time.time() * 1000)}"
                    logger.info("Executing video generation for prompt: '%s' (aspect_ratio=%s)", video_prompt, video_ratio)
                    yield f"data: {json.dumps({'type': 'tool_call', 'toolCallId': tool_call_id, 'toolName': 'video_generation', 'args': {'prompt': video_prompt, 'aspect_ratio': video_ratio}}, ensure_ascii=False)}\n\n"
                    tool_invocations.append({
                        "toolCallId": tool_call_id,
                        "toolName": "video_generation",
                        "args": {"prompt": video_prompt, "aspect_ratio": video_ratio},
                        "state": "call",
                    })

                    try:
                        vid_image_url = parsed_images[0]["data_url"] if parsed_images else None
                        vid_res = await video_gen_service.generate_video(
                            video_prompt,
                            model=selected_video_model,
                            aspect_ratio=video_ratio,
                            free_only=False,
                            image_url=vid_image_url,
                        )
                        vid_bytes = vid_res["bytes"]
                        vid_provider = vid_res.get("provider", "openrouter")
                        vid_model = vid_res.get("model", "unknown")

                        stored_vid_meta = None
                        try:
                            stored_vid_meta = await store_generated_video(
                                data_or_url=vid_bytes,
                                prompt=video_prompt,
                                provider=vid_provider,
                                model=vid_model,
                                ext=vid_res.get("ext", "mp4"),
                            )
                        except Exception as ve:
                            logger.warning("Failed to persist generated video: %s", ve)

                        video_id = stored_vid_meta.get("id") if stored_vid_meta else None
                        if video_id:
                            generated_videos.append(stored_vid_meta)

                        yield f"data: {json.dumps({'type': 'video_result', 'toolCallId': tool_call_id, 'videoId': video_id, 'prompt': video_prompt, 'provider': vid_provider, 'model': vid_model}, ensure_ascii=False)}\n\n"
                        yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': tool_call_id, 'result': {'prompt': video_prompt, 'model': vid_model, 'provider': vid_provider, 'videoId': video_id}}, ensure_ascii=False)}\n\n"
                        if tool_invocations:
                            tool_invocations[-1]["state"] = "result"
                            tool_invocations[-1]["result"] = {"prompt": video_prompt, "model": vid_model, "provider": vid_provider, "videoId": video_id}

                        vid_context_hint = f"\n\n【🎬 AI视频生成系统通知】已成功生成视频（提示词: {video_prompt}，模型: {vid_provider} · {vid_model}）。视频已由前端播放器卡片渲染。请针对用户的原始请求进行得体友好的说明或继续提供相关建议。"
                        append_system_context(messages_payload, vid_context_hint)

                    except Exception as ve:
                        logger.warning("Video generation service failed: %s", str(ve))
                        yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': tool_call_id, 'result': {'error': str(ve)}}, ensure_ascii=False)}\n\n"
                        if tool_invocations:
                            tool_invocations[-1]["state"] = "result"
                            tool_invocations[-1]["result"] = {"error": str(ve)}
                        vid_err_hint = f"\n\n【🎬 AI视频生成失败提示】视频生成失败: {str(ve)}。请在回答中向用户说明原因并给出建议。"
                        append_system_context(messages_payload, vid_err_hint)

            # 2. Check and execute automatic search before streaming LLM tokens
            if need_search and (search_query or search_queries):
                tool_call_id = f"call_{int(time.time() * 1000)}"
                effective_queries = [q for q in (search_queries or [search_query]) if q and q.strip()]
                if not effective_queries:
                    effective_queries = [search_query] if search_query else []
                # 合并展示词（如多个词用 、 连接展示），兼顾前端与可读性
                display_query = " 、 ".join(effective_queries) if len(effective_queries) > 1 else (effective_queries[0] if effective_queries else search_query)
                search_query = display_query  # 同步更新主 query，供下文引用及入库

                logger.info(
                    "Executing web search for queries: %s (mode=%s, topic=%s, time_range=%s)",
                    effective_queries, search_mode, search_topic, search_time_range
                )
                yield f"data: {json.dumps({'type': 'search_start', 'query': display_query}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'type': 'tool_call', 'toolCallId': tool_call_id, 'toolName': 'web_search', 'args': {'query': display_query, 'queries': effective_queries}}, ensure_ascii=False)}\n\n"
                tool_invocations.append({
                    "toolCallId": tool_call_id,
                    "toolName": "web_search",
                    "args": {"query": display_query, "queries": effective_queries},
                    "state": "call",
                })
                try:
                    # 并发拉取各个维度的检索词（每个检索词拉取最多 10 条）
                    search_tasks = [
                        web_search_service.search(
                            q, max_results=10, topic=search_topic, time_range=search_time_range
                        )
                        for q in effective_queries[:3]
                    ]
                    outcomes = await asyncio.gather(*search_tasks, return_exceptions=True)

                    # 结果按 URL 规范化去重聚合，最多取 20 条最相关网页
                    seen_urls = set()
                    aggregated_results = []
                    search_answer = None

                    for outcome in outcomes:
                        if isinstance(outcome, Exception) or not outcome:
                            continue
                        if not search_answer and getattr(outcome, "answer", None):
                            search_answer = outcome.answer
                        for item in getattr(outcome, "results", []) or []:
                            raw_u = (item.get("url") or "").strip()
                            norm_u = raw_u.rstrip("/").lower()
                            if norm_u and norm_u not in seen_urls:
                                seen_urls.add(norm_u)
                                item_copy = dict(item)
                                snippet = item_copy.get("snippet", "")
                                if len(snippet) > 400:
                                    item_copy["snippet"] = snippet[:400].rstrip() + "..."
                                aggregated_results.append(item_copy)
                            if len(aggregated_results) >= 20:
                                break

                    search_results = aggregated_results
                except Exception as se:
                    logger.warning("Web search service failed for '%s': %s", display_query, str(se))
                    search_results = []
                    search_answer = None

                if tool_invocations:
                    tool_invocations[-1]["state"] = "result"
                    tool_invocations[-1]["result"] = search_results

                yield f"data: {json.dumps({'type': 'search_results', 'query': display_query, 'results': search_results, 'answer': search_answer}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': tool_call_id, 'result': search_results}, ensure_ascii=False)}\n\n"

                if search_results or search_answer:
                    search_lines = [
                        f"\n\n【🌐 实时网络检索最新参考资料 (搜索词: {display_query})】"
                    ]
                    if search_answer:
                        search_lines.append(
                            "【检索系统综合摘要（由检索服务自动生成，可能存在偏差，仅供参考，请以下方逐条资料为准交叉验证）】\n"
                            f"{search_answer}"
                        )
                    if search_results:
                        search_lines.append(
                            "【联网资料引用与回答规范（必须严格执行）】\n"
                            "1. 系统已自动联网检索到以下最新网页内容，请以客观、详实、严谨的态度参考这些资料回答用户提问。\n"
                            "2. 【引用紧跟在每句话后面，严禁在全文末尾放注释】：\n"
                            "   - 严禁在全文最底部集中放“### 参考来源”或尾注列表！\n"
                            "   - 每当你的回答中提到来自某个网页的具体事实、数据、政策或结论时，必须直接紧跟在【该句话的句尾】以 Markdown 链接标注引用来源。\n"
                            "   - 引用格式为：[来源: 网站或机构名](对应网页完整URL)\n"
                            "   - 示例写法：\n"
                            "     “日本经产省官方调查预测，到 2030 年 IT 人才缺口最高可达 79 万人 [来源: 经济产业省](https://www.meti.go.jp/...)。而在实际招聘端，云架构师与 AI 工程师的求人倍率持续高居第一 [来源: doda](https://doda.jp/...)。”\n"
                            "   - 链接中的网站/机构名请保持简短精炼，网址必须严格直接使用下方资料中提供的真实网址，严禁虚构任何链接。\n"
                            "   - 网址必须逐字复制，严禁连续重复同一字符或同一段编码片段，严禁自行补全、改写或拼接网址。\n"
                            "   - 若网址过长或包含大量 %XX 百分号编码、无法保证逐字完整复制，宁可只写 [来源: 网站或机构名]（不带链接），也绝不要输出损坏的网址。\n\n"
                            "【已检索到的实时参考资料列表】:"
                        )
                        for idx, r in enumerate(search_results, 1):
                            search_lines.append(f"[{idx}] 《{r['title']}》\n    网址: {r['url']}\n    内容摘要: {r['snippet']}")
                    else:
                        search_lines.append(
                            "检索服务未返回可引用的网页条目。若回答依赖具体事实，请坦诚告知用户缺少可核实的来源，"
                            "严禁虚构引用编号或链接。"
                        )
                    search_context_str = "\n".join(search_lines)

                    append_system_context(messages_payload, search_context_str)

            # 3. First send metadata chunk containing conversation_id and retrieved memories
            meta_chunk = {
                "type": "meta",
                "conversation_id": conv_id,
                "user_message_id": user_msg_record.id,
                "parent_id": effective_user_parent_id,
                "model": model_to_use,
                "retrieved_memories": retrieved_memories,
                "search_results": search_results if search_results else None,
                "search_query": search_query if need_search else None,
                "search_answer": search_answer,
                "context_truncated": context_truncated,
                "dropped_messages_count": dropped_messages_count,
                "created_at": user_created_at.isoformat()
            }
            yield f"data: {json.dumps(meta_chunk, ensure_ascii=False, default=str)}\n\n"

            # 4. Obtain LLM Provider
            provider = get_llm_provider(
                provider=chat_req.provider,
                model=model_to_use,
            )

            # 5. Stream LLM generation tokens with keep-alive heartbeat and real-time leak filter
            stream_window = ""
            suppressed = False
            in_thinking = False
            has_seen_thinking = False
            has_emitted_body_text = False
            thinking_start_time = None
            thinking_end_time = None
            suppress_buf = ""

            extra_llm_kwargs = {}
            if chat_req.max_tokens:
                extra_llm_kwargs["max_tokens"] = chat_req.max_tokens
            if chat_req.reasoning_effort:
                extra_llm_kwargs["reasoning_effort"] = chat_req.reasoning_effort

            # Strict normalization (alternating roles, user-first, non-empty) and prompt caching
            messages_payload = normalize_messages_payload(messages_payload)
            messages_payload = apply_prompt_cache_markers(messages_payload, provider=provider_name)

            agent_completed = False
            if use_agent_loop:
                agent_tool_ctx = ToolContext(
                    user_id=user_id,
                    conversation_id=conv_id,
                    locale=get_locale(),
                    web_search_mode=search_mode,
                    browser_enabled=browser_manager.is_enabled(),
                    search_results=search_results,
                    generated_images=generated_images,
                )
                agent_registry = build_agent_tool_registry(agent_tool_ctx)
                if agent_registry.list_names():
                    agent_messages = [dict(m) for m in messages_payload]
                    append_system_context(agent_messages, "\n\n" + AGENT_BROWSER_SYSTEM_HINT)
                    agent_messages = normalize_messages_payload(agent_messages)
                    agent_messages = apply_prompt_cache_markers(agent_messages, provider=provider_name)

                    agent_run_result = AgentRunResult()
                    agent_iter = run_agent_loop(
                        provider=provider,
                        messages=agent_messages,
                        model=model_to_use,
                        registry=agent_registry,
                        ctx=agent_tool_ctx,
                        run_result=agent_run_result,
                        temperature=temperature,
                        extra_llm_kwargs=extra_llm_kwargs,
                        max_steps=app_settings.AGENT_MAX_STEPS,
                    )
                    next_ev_task: Optional[asyncio.Task] = None
                    agent_idle_seconds = 0
                    agent_max_idle_seconds = 240
                    try:
                        next_ev_task = asyncio.create_task(agent_iter.__anext__())
                        while True:
                            try:
                                ev = await asyncio.wait_for(asyncio.shield(next_ev_task), timeout=15.0)
                                agent_idle_seconds = 0
                            except asyncio.TimeoutError:
                                agent_idle_seconds += 15
                                if agent_idle_seconds >= agent_max_idle_seconds:
                                    raise TimeoutError(f"Agent stream idle timeout after {agent_idle_seconds}s")
                                yield ": keep-alive\n\n"
                                continue
                            except StopAsyncIteration:
                                agent_completed = True
                                break

                            next_ev_task = asyncio.create_task(agent_iter.__anext__())

                            if ev.type == "thinking" and ev.text:
                                if first_token_time is None:
                                    first_token_time = time.time()
                                if not in_thinking:
                                    in_thinking = True
                                    has_seen_thinking = True
                                    if thinking_start_time is None:
                                        thinking_start_time = time.time()
                                    full_assistant_reply.append("<think>\n")
                                    yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': '<think>\n'}, ensure_ascii=False)}\n\n"
                                full_assistant_reply.append(ev.text)
                                yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': ev.text}, ensure_ascii=False)}\n\n"

                            elif ev.type == "text" and ev.text:
                                if first_token_time is None:
                                    first_token_time = time.time()
                                if in_thinking:
                                    in_thinking = False
                                    if thinking_end_time is None:
                                        thinking_end_time = time.time()
                                    full_assistant_reply.append("\n</think>\n\n")
                                    yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': '\n</think>\n\n'}, ensure_ascii=False)}\n\n"
                                if ev.text.strip():
                                    has_emitted_body_text = True
                                full_assistant_reply.append(ev.text)
                                yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': ev.text}, ensure_ascii=False)}\n\n"

                            elif ev.type == "tool_call":
                                if in_thinking:
                                    in_thinking = False
                                    if thinking_end_time is None:
                                        thinking_end_time = time.time()
                                    full_assistant_reply.append("\n</think>\n\n")
                                    yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': '\n</think>\n\n'}, ensure_ascii=False)}\n\n"
                                tool_invocations.append({
                                    "toolCallId": ev.tool_call_id,
                                    "toolName": ev.tool_name,
                                    "args": ev.args or {},
                                    "state": "call",
                                })
                                if ev.tool_name == "web_search" and isinstance(ev.args, dict) and ev.args.get("query"):
                                    yield f"data: {json.dumps({'type': 'search_start', 'query': str(ev.args['query'])}, ensure_ascii=False)}\n\n"
                                yield f"data: {json.dumps({'type': 'tool_call', 'toolCallId': ev.tool_call_id, 'toolName': ev.tool_name, 'args': ev.args or {}}, ensure_ascii=False)}\n\n"

                            elif ev.type == "sse_event" and ev.sse_payload:
                                yield f"data: {json.dumps(ev.sse_payload, ensure_ascii=False, default=str)}\n\n"

                            elif ev.type == "tool_result":
                                for item in reversed(tool_invocations):
                                    if item.get("toolCallId") == ev.tool_call_id:
                                        item["state"] = "result"
                                        item["result"] = ev.result
                                        break
                                yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': ev.tool_call_id, 'result': ev.result}, ensure_ascii=False, default=str)}\n\n"

                        if agent_tool_ctx.search_queries:
                            need_search = True
                            search_query = " 、 ".join(agent_tool_ctx.search_queries)

                    except ToolsNotSupportedError as tne:
                        logger.info(
                            "Model %s does not support native tool calling (%s); falling back to legacy pipeline.",
                            model_to_use, tne,
                        )
                        agent_completed = False
                        agent_run_result = None
                        if search_mode == "auto" and not need_search:
                            try:
                                need_search, search_query, search_queries, search_topic, search_time_range = await evaluate_and_generate_search_query(
                                    user_message=chat_req.message or "",
                                    recent_messages=recent_msgs,
                                    mode=search_mode,
                                    model=model_to_use,
                                    provider=provider_name,
                                )
                                if need_search and (search_query or search_queries):
                                    fb_queries = [q for q in (search_queries or [search_query]) if q and q.strip()][:3]
                                    fb_display = " 、 ".join(fb_queries) if fb_queries else search_query
                                    search_query = fb_display
                                    fb_call_id = f"call_{int(time.time() * 1000)}"
                                    yield f"data: {json.dumps({'type': 'search_start', 'query': fb_display}, ensure_ascii=False)}\n\n"
                                    yield f"data: {json.dumps({'type': 'tool_call', 'toolCallId': fb_call_id, 'toolName': 'web_search', 'args': {'query': fb_display, 'queries': fb_queries}}, ensure_ascii=False)}\n\n"
                                    tool_invocations.append({
                                        "toolCallId": fb_call_id,
                                        "toolName": "web_search",
                                        "args": {"query": fb_display, "queries": fb_queries},
                                        "state": "call",
                                    })
                                    outcomes = await asyncio.gather(
                                        *[
                                            web_search_service.search(q, max_results=10, topic=search_topic, time_range=search_time_range)
                                            for q in fb_queries
                                        ],
                                        return_exceptions=True,
                                    )
                                    seen_urls = set()
                                    for outcome in outcomes:
                                        if isinstance(outcome, Exception) or not outcome:
                                            continue
                                        if not search_answer and getattr(outcome, "answer", None):
                                            search_answer = outcome.answer
                                        for item in getattr(outcome, "results", []) or []:
                                            raw_u = (item.get("url") or "").strip()
                                            norm_u = raw_u.rstrip("/").lower()
                                            if norm_u and norm_u not in seen_urls and len(search_results) < 20:
                                                seen_urls.add(norm_u)
                                                item_copy = dict(item)
                                                if len(item_copy.get("snippet", "")) > 400:
                                                    item_copy["snippet"] = item_copy["snippet"][:400].rstrip() + "..."
                                                search_results.append(item_copy)
                                    tool_invocations[-1]["state"] = "result"
                                    tool_invocations[-1]["result"] = search_results
                                    yield f"data: {json.dumps({'type': 'search_results', 'query': fb_display, 'results': search_results, 'answer': search_answer}, ensure_ascii=False)}\n\n"
                                    yield f"data: {json.dumps({'type': 'tool_result', 'toolCallId': fb_call_id, 'result': search_results}, ensure_ascii=False)}\n\n"
                                    if search_results or search_answer:
                                        fb_lines = [f"\n\n【🌐 实时网络检索最新参考资料 (搜索词: {fb_display})】"]
                                        if search_answer:
                                            fb_lines.append(search_answer)
                                        for idx, r in enumerate(search_results, 1):
                                            fb_lines.append(f"[{idx}] 《{r['title']}》\n    网址: {r['url']}\n    内容摘要: {r['snippet']}")
                                        append_system_context(messages_payload, "\n".join(fb_lines))
                            except Exception as fb_err:
                                logger.warning("Legacy search fallback after ToolsNotSupportedError failed: %s", fb_err)
                    finally:
                        if next_ev_task and not next_ev_task.done():
                            next_ev_task.cancel()
                            try:
                                await next_ev_task
                            except (asyncio.CancelledError, StopAsyncIteration, Exception):
                                pass
                        aclose_agent = getattr(agent_iter, "aclose", None)
                        if callable(aclose_agent):
                            try:
                                await aclose_agent()
                            except Exception:
                                pass

            if not agent_completed:
                token_iter = provider.chat(
                    messages=messages_payload,
                    model=model_to_use,
                    stream=True,
                    temperature=temperature,
                    **extra_llm_kwargs
                )

                next_token_task = asyncio.create_task(token_iter.__anext__())
                idle_seconds = 0
                max_idle_seconds = 180

                try:
                    while True:
                        try:
                            # Keep-alive heartbeat: wait at most 15s for next token.
                            # Using asyncio.shield prevents wait_for's timeout from cancelling the
                            # underlying stream task while deep reasoning models are generating thoughts.
                            token = await asyncio.wait_for(asyncio.shield(next_token_task), timeout=15.0)
                            idle_seconds = 0
                        except asyncio.TimeoutError:
                            idle_seconds += 15
                            if idle_seconds >= max_idle_seconds:
                                raise TimeoutError(f"LLM stream idle timeout after {idle_seconds}s")
                            yield ": keep-alive\n\n"
                            continue
                        except StopAsyncIteration:
                            break

                        # Create task for next token before processing current token
                        next_token_task = asyncio.create_task(token_iter.__anext__())

                        if first_token_time is None:
                            first_token_time = time.time()
                        full_assistant_reply.append(token)
                        stream_window += token

                        # Handle suppression if inside a leak block
                        if suppressed:
                            suppress_buf += token
                            # Recover when closing tag is encountered in suppression buffer
                            recovered = False
                            for close_tag in LEAK_CLOSING:
                                if close_tag in suppress_buf:
                                    recovered = True
                                    break
                            if recovered:
                                suppressed = False
                                suppress_buf = ""
                                stream_window = ""
                            elif len(suppress_buf) > 250:
                                # False positive: release suppressed buffer so real content is never swallowed or lost
                                suppressed = False
                                if suppress_buf.strip():
                                    has_emitted_body_text = True
                                yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': suppress_buf}, ensure_ascii=False)}\n\n"
                                suppress_buf = ""
                                stream_window = ""
                            continue

                        # Process thinking state transitions cleanly (handles tag split across tokens)
                        if in_thinking:
                            # Inside thinking block: check for "</think>"
                            if "</think>" in stream_window:
                                idx = stream_window.find("</think>")
                                thought_part = stream_window[:idx]
                                if thought_part:
                                    delta_payload = {
                                        "type": "content",
                                        "conversation_id": conv_id,
                                        "delta": thought_part
                                    }
                                    yield f"data: {json.dumps(delta_payload, ensure_ascii=False)}\n\n"
                                yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': '</think>'}, ensure_ascii=False)}\n\n"
                                in_thinking = False
                                if thinking_end_time is None:
                                    thinking_end_time = time.time()
                                stream_window = stream_window[idx + len("</think>"):]
                                # Fall through to allow any remainder after </think> to be processed as normal content
                            else:
                                # Hold back if stream_window ends with a prefix of "</think>" (e.g. "</", "</th")
                                close_tag = "</think>"
                                hold_back = 0
                                for i in range(len(close_tag) - 1, 0, -1):
                                    if stream_window.endswith(close_tag[:i]):
                                        hold_back = i
                                        break
                                if hold_back > 0:
                                    safe_len = len(stream_window) - hold_back
                                    if safe_len > 0:
                                        to_send = stream_window[:safe_len]
                                        stream_window = stream_window[safe_len:]
                                        yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': to_send}, ensure_ascii=False)}\n\n"
                                else:
                                    if stream_window:
                                        yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': stream_window}, ensure_ascii=False)}\n\n"
                                        stream_window = ""
                                continue

                        # Outside thinking block: only enter "<think>" if at the very start of the reply
                        # (before any visible body text has been emitted) so literal "<think>" in answer prose/code
                        # never triggers an auto-appended "</think>" at stream completion.
                        if not has_seen_thinking and not has_emitted_body_text and "<think>" in stream_window:
                            idx = stream_window.find("<think>")
                            pre_part = stream_window[:idx]
                            if not pre_part.strip():
                                if pre_part:
                                    yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': pre_part}, ensure_ascii=False)}\n\n"
                                yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': '<think>'}, ensure_ascii=False)}\n\n"
                                in_thinking = True
                                has_seen_thinking = True
                                if thinking_start_time is None:
                                    thinking_start_time = time.time()
                                stream_window = stream_window[idx + len("<think>"):]
                                continue

                        # Check leak triggers outside thinking
                        matched_trigger = False
                        for trig in LEAK_TRIGGERS:
                            if trig in stream_window:
                                trig_pos = stream_window.find(trig)
                                safe_part = stream_window[:trig_pos]
                                if safe_part:
                                    if safe_part.strip():
                                        has_emitted_body_text = True
                                    delta_payload = {
                                        "type": "content",
                                        "conversation_id": conv_id,
                                        "delta": safe_part
                                    }
                                    yield f"data: {json.dumps(delta_payload, ensure_ascii=False)}\n\n"
                                suppress_buf = stream_window[trig_pos:]
                                stream_window = ""
                                suppressed = True
                                matched_trigger = True
                                break
                        if matched_trigger:
                            continue

                        # Check if stream_window ends with a prefix of "<think>" or a tool call trigger (min prefix length: 2)
                        hold_back = 0
                        candidate_prefixes = ["<|tool", "<|plugin", "<|action", "<tool_call", "<function_call", "[ACTION:", "[SEARCH:"]
                        if not has_seen_thinking and not has_emitted_body_text:
                            candidate_prefixes.insert(0, "<think>")
                        for trig in candidate_prefixes:
                            for i in range(len(trig) - 1, 1, -1):
                                if stream_window.endswith(trig[:i]):
                                    hold_back = max(hold_back, i)
                                    break

                        if hold_back > 0:
                            safe_len = len(stream_window) - hold_back
                            if safe_len > 0:
                                to_send = stream_window[:safe_len]
                                stream_window = stream_window[safe_len:]
                                if to_send.strip():
                                    has_emitted_body_text = True
                                delta_payload = {
                                    "type": "content",
                                    "conversation_id": conv_id,
                                    "delta": to_send
                                }
                                yield f"data: {json.dumps(delta_payload, ensure_ascii=False)}\n\n"
                        else:
                            if stream_window:
                                if stream_window.strip():
                                    has_emitted_body_text = True
                                delta_payload = {
                                    "type": "content",
                                    "conversation_id": conv_id,
                                    "delta": stream_window
                                }
                                yield f"data: {json.dumps(delta_payload, ensure_ascii=False)}\n\n"
                                stream_window = ""

                    # Flush remaining window or any unrecovered suppression buffer
                    if stream_window and not suppressed:
                        delta_payload = {
                            "type": "content",
                            "conversation_id": conv_id,
                            "delta": stream_window
                        }
                        yield f"data: {json.dumps(delta_payload, ensure_ascii=False)}\n\n"
                    elif suppressed and suppress_buf:
                        delta_payload = {
                            "type": "content",
                            "conversation_id": conv_id,
                            "delta": suppress_buf
                        }
                        yield f"data: {json.dumps(delta_payload, ensure_ascii=False)}\n\n"

                finally:
                    if next_token_task and not next_token_task.done():
                        next_token_task.cancel()
                        try:
                            await next_token_task
                        except (asyncio.CancelledError, StopAsyncIteration, Exception):
                            pass
                    aclose_fn = getattr(token_iter, "aclose", None)
                    if callable(aclose_fn):
                        try:
                            await aclose_fn()
                        except Exception:
                            pass

            # Ensure <think> tag is cleanly closed if model aborted mid-thought
            if in_thinking:
                close_think = "\n</think>\n\n"
                full_assistant_reply.append(close_think)
                yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': close_think}, ensure_ascii=False)}\n\n"
                in_thinking = False
                if thinking_end_time is None:
                    thinking_end_time = time.time()

            # Check if assistant reply yielded any visible main body outside of <think>...</think>
            current_raw_reply = "".join(full_assistant_reply)
            has_body_text = bool(_strip_thinking_blocks(current_raw_reply))
            if not has_body_text and finish_reason in ("stop", "length", None) and not error_text:
                logger.warning("Model finished without body text for conversation %s, triggering auto-completion fallback", conv_id)
                try:
                    recovery_messages = [
                        {"role": "system", "content": "你是一个智能助理。请直接根据用户的最新提问给出清晰、全面、详细的中文解答。严禁输出任何思考标签或内部标签，直接给出正文："},
                        {"role": "user", "content": full_user_text or chat_req.message or ""}
                    ]
                    recovered = await provider.complete(
                        messages=recovery_messages,
                        model=model_to_use,
                        temperature=0.3,
                        max_tokens=1500
                    )
                    if recovered and recovered.strip():
                        recovered_text = sanitize_llm_output(recovered, search_results).strip()
                        recovered_text = _strip_thinking_blocks(recovered_text)
                        if recovered_text:
                            yield f"data: {json.dumps({'type': 'content', 'conversation_id': conv_id, 'delta': recovered_text}, ensure_ascii=False)}\n\n"
                            full_assistant_reply.append(recovered_text)
                except Exception as rec_err:
                    logger.warning("Auto-completion fallback failed for conversation %s: %s", conv_id, rec_err)

            # Capture upstream finish_reason from provider (e.g. length, content_filter, stop)
            if agent_run_result and agent_run_result.finish_reason and finish_reason == "stop":
                finish_reason = agent_run_result.finish_reason
            elif provider and getattr(provider, "last_finish_reason", None) and finish_reason == "stop":
                finish_reason = provider.last_finish_reason


        except asyncio.CancelledError:
            finish_reason = "abort"
            yield_allowed = False
            was_cancelled = True
            logger.info("Stream cancelled by client for conversation %s; persisting partial reply", conv_id)

        except GeneratorExit:
            finish_reason = "abort"
            yield_allowed = False
            logger.info("Stream iterator closing for conversation %s; persisting partial reply", conv_id)

        except Exception as e:
            finish_reason = "error"
            error_code, friendly_msg = _format_llm_error(e)
            error_text = f"**❌ {friendly_msg}**"
            logger.error(
                "Error during LLM streaming for user %s (code=%s, type=%s): %s",
                user_id, error_code, type(e).__name__, e, exc_info=True,
            )

            error_payload = {
                "type": "error",
                "conversation_id": conv_id,
                "error": error_text,
                "error_code": error_code,
                "finish_reason": finish_reason,
            }
            yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"

        finally:
            if agent_tool_ctx is not None:
                try:
                    await agent_tool_ctx.aclose()
                except Exception as close_err:
                    logger.warning("Failed to close browser session for conv %s: %s", conv_id, close_err)

        # Ensure <think> tag is cleanly closed even if the stream was aborted/errored mid-thought
        if in_thinking:
            full_assistant_reply.append("\n</think>\n\n")
            in_thinking = False
            if thinking_end_time is None:
                thinking_end_time = time.time()

        # 9. Calculate latency, reply time and accurate token stats
        duration_ms = max(20, int((time.time() - start_time) * 1000))
        ttft_ms = max(0, int((first_token_time - start_time) * 1000)) if first_token_time else 0
        if has_seen_thinking and thinking_start_time:
            t_end = thinking_end_time or time.time()
            thinking_duration_ms = max(0, int((t_end - thinking_start_time) * 1000))
        else:
            thinking_duration_ms = 0
        reply_created_at = datetime.now(timezone.utc)
        assistant_content = sanitize_llm_output("".join(full_assistant_reply), search_results)

        if agent_run_result and agent_run_result.total_tokens > 0:
            prompt_tokens = agent_run_result.prompt_tokens
            completion_tokens = agent_run_result.completion_tokens
        else:
            usage = getattr(provider, "last_usage", None) or {}
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")

        # Fallback estimation when provider did not report usage
        try:
            if not prompt_tokens:
                prompt_text = " ".join(
                    str(m.get("content") or "") for m in messages_payload
                )
                prompt_tokens = estimate_token_count(prompt_text)
            if not completion_tokens:
                completion_tokens = estimate_token_count(assistant_content)
        except Exception as est_err:
            logger.warning(
                "Token estimation failed for conversation %s: %s", conv_id, est_err
            )

        prompt_tokens = int(prompt_tokens or 0)
        completion_tokens = int(completion_tokens or 0)
        total_tokens = prompt_tokens + completion_tokens

        # Persist error or refusal if content is empty
        if not assistant_content.strip():
            if error_text:
                assistant_content = error_text
            elif finish_reason == "abort":
                assistant_content = "*(用户已中止本次回答)*"
            elif finish_reason == "content_filter":
                assistant_content = "⚠️ 该提问触发了上游模型内容安全审核拦截（Content Filter），未返回有效回复内容。"
            elif finish_reason == "length":
                assistant_content = "⚠️ 模型在开始生成时即已达到单次最大 Token 限制，未能完成输出。"

        # Resolve actual model display name (e.g. "openrouter/free (llama-3.3-70b)")
        actual_model_id = (
            (agent_run_result.last_model if agent_run_result else None)
            or getattr(provider, "last_model", None)
        )
        recorded_model_name = model_to_use
        if actual_model_id and actual_model_id.lower() != model_to_use.lower():
            clean_sub_model = actual_model_id.split("/")[-1].replace(":free", "")
            recorded_model_name = f"{model_to_use} ({clean_sub_model})"
        if recorded_model_name and len(recorded_model_name) > 100:
            recorded_model_name = recorded_model_name[:100]

        safe_search_query = (search_query[:255] if search_query else None) if need_search else None
        safe_finish_reason = (finish_reason[:20] if finish_reason else "stop")

        last_persist_error: Optional[str] = None

        async def _save_assistant_reply() -> Optional[str]:
            nonlocal last_persist_error
            retry_delays = (0.0, 0.25, 0.75)
            for attempt, delay in enumerate(retry_delays, 1):
                if delay > 0:
                    await asyncio.sleep(delay)
                try:
                    async with AsyncSessionLocal() as save_db:
                        # Update conversation updated_at so latest chat is at the top
                        c_stmt = select(Conversation).where(Conversation.id == conv_id)
                        c_rec = (await save_db.execute(c_stmt)).scalar_one_or_none()
                        if c_rec:
                            c_rec.updated_at = reply_created_at
                            c_rec.last_message_at = reply_created_at

                        assistant_msg_record = Message(
                            conversation_id=conv_id,
                            role="assistant",
                            content=assistant_content,
                            model=recorded_model_name,
                            parent_id=user_msg_record.id,
                            token_usage=total_tokens,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            duration_ms=duration_ms,
                            thinking_duration_ms=thinking_duration_ms,
                            finish_reason=safe_finish_reason,
                            search_results=json.dumps(search_results, ensure_ascii=False) if search_results else None,
                            search_query=safe_search_query,
                            tool_invocations=json.dumps(tool_invocations, ensure_ascii=False) if tool_invocations else None,
                            generated_images=json.dumps(generated_images, ensure_ascii=False) if generated_images else None,
                            generated_videos=json.dumps(generated_videos, ensure_ascii=False) if generated_videos else None,
                            created_at=reply_created_at
                        )
                        save_db.add(assistant_msg_record)
                        await save_db.flush()

                        for img_item in generated_images:
                            img_id = img_item.get("id") if isinstance(img_item, dict) else None
                            if img_id:
                                save_db.add(MediaAsset(
                                    id=img_id,
                                    user_id=user_id,
                                    conversation_id=conv_id,
                                    message_id=assistant_msg_record.id,
                                    kind="image",
                                ))
                        for vid_item in generated_videos:
                            vid_id = vid_item.get("id") if isinstance(vid_item, dict) else None
                            if vid_id:
                                save_db.add(MediaAsset(
                                    id=vid_id,
                                    user_id=user_id,
                                    conversation_id=conv_id,
                                    message_id=assistant_msg_record.id,
                                    kind="video",
                                ))

                        await save_db.commit()
                        last_persist_error = None
                        return assistant_msg_record.id
                except Exception as persist_err:
                    last_persist_error = str(persist_err)
                    logger.warning(
                        "Attempt %d/%d to persist assistant reply for conversation %s failed: %s",
                        attempt, len(retry_delays), conv_id, persist_err,
                        exc_info=(attempt == len(retry_delays)),
                    )
            return None

        is_successful_turn = bool(
            assistant_content.strip()
            and finish_reason not in ("error", "abort")
            and not error_text
        )

        # Start title generation, follow-up suggestions, and memory extraction tasks concurrently with DB reply persistence
        user_for_title = _prepare_user_text_for_title(chat_req.message, parsed_docs, parsed_images)
        title_task: Optional[asyncio.Task] = None
        suggestions_task: Optional[asyncio.Task] = None
        memory_task: Optional[asyncio.Task] = None
        assistant_message_id: Optional[str] = None
        assistant_saved_event = asyncio.Event()

        if is_successful_turn and should_generate_title:
            clean_assistant_for_title = _prepare_assistant_text_for_title(
                assistant_content, generated_images, generated_videos
            )

            async def _run_and_persist_title() -> Optional[str]:
                try:
                    new_title = await _generate_conversation_title(
                        user_for_title,
                        clean_assistant_for_title,
                        model_to_use,
                        provider_name,
                    )
                    if new_title:
                        persisted = new_title[:50]
                        async with AsyncSessionLocal() as title_db:
                            t_stmt = select(Conversation).where(Conversation.id == conv_id)
                            t_rec = (await title_db.execute(t_stmt)).scalar_one_or_none()
                            if t_rec:
                                current_title = (t_rec.title or "").strip()
                                if current_title == initial_conv_title or current_title in DEFAULT_CONVERSATION_TITLES:
                                    t_rec.title = persisted
                                    await title_db.commit()
                                    return persisted
                                return None
                except Exception as title_err:
                    logger.warning("Failed to generate conversation title: %s", title_err)
                return None

            title_task = asyncio.create_task(_run_and_persist_title())
            _background_persist_tasks.add(title_task)
            title_task.add_done_callback(_background_persist_tasks.discard)

        if is_successful_turn and getattr(chat_req, "suggest_followups", False):
            clean_assistant_for_sug = _strip_thinking_blocks(assistant_content) or assistant_content[:600]
            suggestions_task = asyncio.create_task(
                _generate_followup_suggestions(
                    user_for_title,
                    clean_assistant_for_sug,
                    model_to_use,
                    provider_name,
                )
            )

        if is_successful_turn and use_memory:
            clean_assistant = _strip_thinking_blocks(assistant_content)
            if not clean_assistant:
                clean_assistant = assistant_content[:2000]

            user_content_for_memory = chat_req.message.strip() if chat_req.message else (
                memory_text("uploaded_file").format(name=parsed_docs[0]['name']) if parsed_docs else memory_text("uploaded_image")
            )
            extraction_messages = []
            # Provide preceding turn context for multi-turn pronoun & topic grounding
            if recent_msgs and len(recent_msgs) >= 2:
                for pm in recent_msgs[-2:]:
                    pm_role = getattr(pm, "role", None) or (pm.get("role") if isinstance(pm, dict) else "user")
                    pm_content = getattr(pm, "content", None) or (pm.get("content") if isinstance(pm, dict) else "")
                    if pm_content and pm_role in ("user", "assistant"):
                        cleaned_pm = _strip_thinking_blocks(str(pm_content))
                        if cleaned_pm:
                            extraction_messages.append({"role": pm_role, "content": cleaned_pm[:600]})

            extraction_messages.extend([
                {"role": "user", "content": user_content_for_memory},
                {"role": "assistant", "content": clean_assistant}
            ])
            memory_model_to_use = getattr(user_settings, "memory_model", None) or "openai/gpt-4o-mini"

            async def _run_and_persist_memory() -> List[str]:
                try:
                    facts = await schedule_memory_extraction(
                        user_id=user_id,
                        messages=extraction_messages,
                        metadata={
                            "conversation_id": conv_id,
                            "source_messages": extraction_messages,
                        },
                        memory_model=memory_model_to_use,
                    )
                    if facts:
                        await assistant_saved_event.wait()
                        if assistant_message_id:
                            async with AsyncSessionLocal() as mem_db:
                                m_rec = await mem_db.get(Message, assistant_message_id)
                                if m_rec:
                                    m_rec.memory_updated = json.dumps(facts, ensure_ascii=False)
                                    await mem_db.commit()
                    return facts or []
                except Exception as mem_err:
                    logger.warning("Memory extraction background task skipped/failed: %s", mem_err)
                    return []

            memory_task = asyncio.create_task(_run_and_persist_memory())
            _background_persist_tasks.add(memory_task)
            memory_task.add_done_callback(_background_persist_tasks.discard)

        # Persist assistant reply before emitting done payload
        if assistant_content.strip():
            if finish_reason == "abort":
                # Current ASGI request task is cancelled. Running DB operations directly
                # in this cancelled task raises CancelledError and triggers AsyncAdaptedQueuePool
                # connection termination errors.
                # Scheduling persistence in an uncancelled background task ensures the partial reply
                # is reliably written and the DB connection is cleanly returned to the pool.
                persist_task = asyncio.create_task(_save_assistant_reply())
                _background_persist_tasks.add(persist_task)
                persist_task.add_done_callback(_background_persist_tasks.discard)
            else:
                assistant_message_id = await _save_assistant_reply()
        assistant_saved_event.set()

        # Signal completion with complete metadata (only emit done if stream finished without unrecoverable error)
        persisted_ok = bool(assistant_message_id) or not assistant_content.strip() or finish_reason == "abort"
        done_payload = {
            "type": "done",
            "conversation_id": conv_id,
            "message_id": assistant_message_id,
            "persisted": persisted_ok,
            **({"persist_error": last_persist_error} if not persisted_ok and last_persist_error else {}),
            "parent_id": user_msg_record.id,
            "content": assistant_content,
            "model": recorded_model_name,
            "duration_ms": duration_ms,
            "ttft_ms": ttft_ms,
            "thinking_duration_ms": thinking_duration_ms,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "created_at": reply_created_at.isoformat(),
            "finish_reason": finish_reason,
            "search_results": search_results if search_results else None,
            "search_query": safe_search_query,
            "search_answer": search_answer,
            "tool_invocations": tool_invocations if tool_invocations else None,
            "generated_images": generated_images if generated_images else None,
            "generated_videos": generated_videos if generated_videos else None,
        }
        if yield_allowed and finish_reason != "error":
            yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

        # 10. Background housekeeping: conversation title + follow-up suggestions + memory extraction
        if is_successful_turn:
            if title_task is not None:
                try:
                    # Shield so client disconnect after 'done' never cancels DB title persistence
                    new_title = await asyncio.wait_for(asyncio.shield(title_task), timeout=8.0)
                    if new_title and yield_allowed:
                        yield f"data: {json.dumps({'type': 'title', 'conversation_id': conv_id, 'title': new_title}, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    logger.info("Title generation still running in background for conversation %s", conv_id)
                except (asyncio.CancelledError, GeneratorExit):
                    yield_allowed = False
                    was_cancelled = True
                except Exception as title_err:
                    logger.warning("Failed to emit conversation title: %s", title_err)

            if suggestions_task is not None:
                try:
                    if yield_allowed:
                        suggestions = await suggestions_task
                        if suggestions and yield_allowed:
                            yield f"data: {json.dumps({'type': 'suggestions', 'conversation_id': conv_id, 'suggestions': suggestions}, ensure_ascii=False)}\n\n"
                    else:
                        suggestions_task.cancel()
                except (asyncio.CancelledError, GeneratorExit):
                    yield_allowed = False
                    was_cancelled = True
                except Exception as sug_err:
                    logger.warning("Failed to generate follow-up suggestions: %s", sug_err)

            # Await memory extraction result (shielded so timeout or client disconnect never cancels persistence)
            if use_memory:
                if memory_task is not None and yield_allowed:
                    try:
                        extracted_facts = await asyncio.wait_for(
                            asyncio.shield(memory_task),
                            timeout=15.0,
                        )
                        if extracted_facts and yield_allowed:
                            yield f"data: {json.dumps({'type': 'memory_updated', 'conversation_id': conv_id, 'facts': extracted_facts}, ensure_ascii=False)}\n\n"
                    except (asyncio.CancelledError, GeneratorExit):
                        yield_allowed = False
                        was_cancelled = True
                    except Exception as mem_extract_err:
                        logger.debug("Memory extraction inline wait skipped/failed: %s", mem_extract_err)

                # Trigger dreaming summarization if message interval reached
                try:
                    from sqlalchemy import func
                    async with AsyncSessionLocal() as count_db:
                        count_stmt = select(func.count()).where(
                            Message.conversation_id == conv_id
                        )
                        total_msg_count: int = (await count_db.execute(count_stmt)).scalar() or 0

                    # Build plain-dict snapshots of recent messages for the executor
                    dreaming_messages = [
                        {"role": m.role, "content": m.content}
                        for m in recent_msgs  # recent_msgs already fetched above
                    ] + [
                        {"role": "user",      "content": user_content_for_memory},
                        {"role": "assistant", "content": clean_assistant},
                    ]

                    await schedule_dreaming(
                        user_id=user_id,
                        conv_id=conv_id,
                        total_message_count=total_msg_count,
                        recent_messages=dreaming_messages,
                        memory_model=memory_model_to_use,
                    )
                except Exception as dream_err:
                    logger.warning("Failed to schedule dreaming for user %s: %s", user_id, dream_err)

        if was_cancelled:
            raise asyncio.CancelledError()


    return StreamingResponse(
        sse_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


class FollowupSuggestionRequest(BaseModel):
    conversation_id: str
    message_id: Optional[str] = None


@router.post("/suggestions", response_model=List[str])
async def get_followup_suggestions(
    req: FollowupSuggestionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate 3 contextual follow-up questions for a message, just like ChatGPT."""
    conv = await db.get(Conversation, req.conversation_id)
    if not conv or conv.user_id != current_user.id or conv.is_deleted:
        raise ApiError(status_code=status.HTTP_404_NOT_FOUND, code="CONVERSATION_NOT_FOUND")

    user_text = ""
    assistant_text = ""
    if req.message_id:
        target_msg = await db.get(Message, req.message_id)
        if not target_msg or target_msg.conversation_id != req.conversation_id:
            return []
        if target_msg.role == "assistant":
            assistant_text = target_msg.content
            if target_msg.parent_id:
                parent_msg = await db.get(Message, target_msg.parent_id)
                if parent_msg and parent_msg.conversation_id == req.conversation_id:
                    user_text = parent_msg.content
        elif target_msg.role == "user":
            user_text = target_msg.content
    else:
        stmt = (
            select(Message)
            .where(Message.conversation_id == req.conversation_id)
            .order_by(Message.created_at.desc())
            .limit(2)
        )
        msgs = (await db.execute(stmt)).scalars().all()
        if not msgs:
            return []

        for m in reversed(msgs):
            if m.role == "user":
                user_text = m.content
            elif m.role == "assistant":
                assistant_text = m.content

    if not assistant_text:
        return []

    model_to_use = conv.model or app_settings.DEFAULT_MODEL
    provider_name = detect_provider(model_to_use)

    clean_assistant = _strip_thinking_blocks(assistant_text)
    return await _generate_followup_suggestions(
        user_text,
        clean_assistant,
        model_to_use,
        provider_name,
    )
