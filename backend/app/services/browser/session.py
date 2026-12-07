"""Safe headless Playwright browser manager and interactive live browser sessions."""

import asyncio
import base64
import importlib.util
import logging
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.core.config import settings
from app.core.net import UnsafeURLError, ensure_public_url
from app.services.context_manager import sanitize_untrusted_content

logger = logging.getLogger("browser_service")

DEFAULT_VIEWPORT_WIDTH = 1280
DEFAULT_VIEWPORT_HEIGHT = 800

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

LOCALE_MAP = {
    "zh-CN": "zh-CN",
    "zh-TW": "zh-TW",
    "en": "en-US",
    "ja": "ja-JP",
}

CAPTCHA_MARKERS = (
    "verify you are human",
    "checking if the site connection is secure",
    "just a moment...",
    "cf-turnstile",
    "g-recaptcha",
    "h-captcha",
    "are you a robot",
    "请完成安全验证",
    "人机验证",
    "私はロボットではありません",
)

ALLOWED_USER_KEYS = frozenset({
    "Enter",
    "Backspace",
    "Tab",
    "Escape",
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
    "Space",
    "PageUp",
    "PageDown",
    "Home",
    "End",
    "Delete",
})

# Read-only DOM inspection script that indexes visible interactive elements
# with temporary data-apiapia-id attributes and extracts readable page text.
SNAPSHOT_JS = r"""
({ maxElements, maxTextChars }) => {
  document.querySelectorAll('[data-apiapia-id]').forEach(el => {
    el.removeAttribute('data-apiapia-id');
  });

  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 800;

  const isVisible = (el) => {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (!style || style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') === 0) {
      return false;
    }
    const rect = el.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return false;
    return true;
  };

  const selector = [
    'a[href]',
    'button',
    'input:not([type="hidden"])',
    'textarea',
    'select',
    '[role="button"]',
    '[role="link"]',
    '[role="textbox"]',
    '[role="searchbox"]',
    '[role="tab"]',
    '[role="menuitem"]',
    '[contenteditable="true"]'
  ].join(',');

  const candidates = [];
  const seen = new Set();
  document.querySelectorAll(selector).forEach(el => {
    if (seen.has(el) || !isVisible(el)) return;
    seen.add(el);
    const rect = el.getBoundingClientRect();
    const inViewport = rect.bottom >= 0 && rect.top <= vh * 1.3 && rect.right >= 0 && rect.left <= vw;
    const text = (
      el.innerText ||
      el.value ||
      el.getAttribute('aria-label') ||
      el.getAttribute('placeholder') ||
      el.getAttribute('title') ||
      ''
    ).replace(/\s+/g, ' ').trim();
    const tag = el.tagName.toLowerCase();
    if (!text && tag !== 'input' && tag !== 'textarea' && tag !== 'select') return;
    candidates.push({ el, inViewport, top: rect.top, tag, text });
  });

  candidates.sort((a, b) => {
    if (a.inViewport !== b.inViewport) return a.inViewport ? -1 : 1;
    return a.top - b.top;
  });

  const elements = [];
  let idx = 1;
  for (const item of candidates) {
    if (elements.length >= maxElements) break;
    const el = item.el;
    el.setAttribute('data-apiapia-id', String(idx));
    const entry = {
      id: idx,
      tag: item.tag,
      text: item.text.slice(0, 90),
    };
    const typeAttr = el.getAttribute('type');
    if (typeAttr) entry.type = typeAttr;
    const roleAttr = el.getAttribute('role');
    if (roleAttr) entry.role = roleAttr;
    const placeholder = el.getAttribute('placeholder');
    if (placeholder && placeholder !== item.text) entry.placeholder = placeholder.slice(0, 60);
    if (item.tag === 'a') {
      const href = el.href || el.getAttribute('href') || '';
      if (href && !href.startsWith('javascript:')) {
        entry.href = href.slice(0, 140);
      }
    }
    elements.push(entry);
    idx += 1;
  }

  const rawText = (document.body && document.body.innerText) ? document.body.innerText : '';
  const cleanedText = rawText
    .replace(/\r/g, '')
    .replace(/[ \t]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim();

  const truncated = cleanedText.length > maxTextChars;
  const pageText = truncated ? cleanedText.slice(0, maxTextChars) : cleanedText;

  return {
    url: window.location.href,
    title: document.title || '',
    scrollY: Math.round(window.scrollY || 0),
    scrollHeight: Math.round((document.documentElement && document.documentElement.scrollHeight) || 0),
    viewportHeight: vh,
    text: pageText,
    textTruncated: truncated,
    elements,
  };
}
"""


class BrowserError(RuntimeError):
    """Base error raised by browser automation tools."""


class BrowserUnavailableError(BrowserError):
    """Raised when Playwright or Chromium is not installed / disabled."""


def normalize_target_url(raw_url: str) -> str:
    """Ensure a user/LLM-provided URL includes an http(s) scheme."""
    candidate = (raw_url or "").strip()
    if not candidate:
        raise BrowserError("网址不能为空")
    if "://" not in candidate:
        if re.match(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(/.*)?$", candidate):
            candidate = "https://" + candidate
    return candidate


def _detect_captcha(title: str, text: str) -> bool:
    combined = f"{title}\n{text[:1500]}".lower()
    return any(marker in combined for marker in CAPTCHA_MARKERS)


class BrowserManager:
    """Lazy-initialized shared Chromium process with live session registry & idle reaper."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._playwright: Any = None
        self._browser: Any = None
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._sessions: Dict[str, "BrowserSession"] = {}
        self._reaper_task: Optional[asyncio.Task] = None

    @staticmethod
    def is_installed() -> bool:
        return importlib.util.find_spec("playwright") is not None

    def is_enabled(self) -> bool:
        return bool(getattr(settings, "BROWSER_ENABLED", True)) and self.is_installed()

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            limit = max(1, int(getattr(settings, "BROWSER_MAX_CONCURRENT_SESSIONS", 4)))
            self._semaphore = asyncio.Semaphore(limit)
        return self._semaphore

    def _ensure_reaper(self) -> None:
        if self._reaper_task is not None and not self._reaper_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
            self._reaper_task = loop.create_task(self._reaper_loop(), name="browser-session-reaper")
        except RuntimeError:
            pass

    async def _reaper_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(30.0)
                await self.reap_idle_sessions()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Browser session reaper error: %s", exc)

    async def reap_idle_sessions(self) -> int:
        ttl = max(30, int(getattr(settings, "BROWSER_SESSION_IDLE_TTL_SECONDS", 180)))
        now = time.time()
        to_close: List[BrowserSession] = []
        for sess in list(self._sessions.values()):
            if sess.closed:
                self._sessions.pop(sess.session_id, None)
                continue
            if not sess.in_agent_turn and (now - sess.last_activity_at) >= ttl:
                to_close.append(sess)
        for sess in to_close:
            logger.info("Reaping idle browser session %s (user=%s)", sess.session_id, sess.user_id)
            await sess.close()
        return len(to_close)

    def _evict_excess_user_sessions(self, user_id: str, keep_id: str) -> None:
        max_per_user = max(1, int(getattr(settings, "BROWSER_MAX_USER_SESSIONS", 2)))
        user_sessions = [
            s for s in self._sessions.values()
            if s.user_id == user_id and s.session_id != keep_id and not s.closed and not s.in_agent_turn
        ]
        if len(user_sessions) < max_per_user:
            return
        user_sessions.sort(key=lambda s: s.last_activity_at)
        excess = user_sessions[: len(user_sessions) - max_per_user + 1]
        for old in excess:
            try:
                asyncio.get_running_loop().create_task(old.close())
            except RuntimeError:
                pass

    async def get_browser(self) -> Any:
        if not getattr(settings, "BROWSER_ENABLED", True):
            raise BrowserUnavailableError("浏览器功能已在服务端配置中关闭（BROWSER_ENABLED=false）。")
        if not self.is_installed():
            raise BrowserUnavailableError(
                "尚未安装 Playwright 浏览器依赖。请运行 `pip install playwright && playwright install chromium` 后重试。"
            )

        async with self._lock:
            if self._browser is not None:
                try:
                    if self._browser.is_connected():
                        return self._browser
                except Exception:
                    pass
                await self._close_locked()

            try:
                from playwright.async_api import async_playwright

                self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(
                    headless=True,
                    args=[
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                        "--disable-blink-features=AutomationControlled",
                    ],
                )
                logger.info("Playwright headless Chromium launched successfully.")
                return self._browser
            except Exception as e:
                await self._close_locked()
                raise BrowserUnavailableError(
                    f"启动内置 Chromium 浏览器失败（请确认已执行 `playwright install chromium`）: {e}"
                ) from e

    async def _close_locked(self) -> None:
        if self._browser is not None:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    async def close(self) -> None:
        if self._reaper_task and not self._reaper_task.done():
            self._reaper_task.cancel()
            try:
                await self._reaper_task
            except asyncio.CancelledError:
                pass
            self._reaper_task = None

        for sess in list(self._sessions.values()):
            try:
                await sess.close()
            except Exception:
                pass
        self._sessions.clear()

        async with self._lock:
            await self._close_locked()
        logger.info("Playwright browser manager shut down.")

    def create_session(self, locale: str = "zh-CN", user_id: str = "") -> "BrowserSession":
        sess = BrowserSession(self, locale=locale, user_id=user_id)
        if user_id:
            self._sessions[sess.session_id] = sess
            self._ensure_reaper()
            self._evict_excess_user_sessions(user_id=user_id, keep_id=sess.session_id)
        return sess

    def get_session(self, session_id: str) -> Optional["BrowserSession"]:
        sess = self._sessions.get(session_id)
        if sess is None or sess.closed:
            return None
        return sess

    async def release_turn_session(self, sess: "BrowserSession", keep_alive: bool = True) -> None:
        """Called when a chat turn ends: keep open page alive for interactive takeover or close if unused."""
        sess.in_agent_turn = False
        sess.resume_for_agent()
        sess.touch()
        if not keep_alive or not sess.has_open_page():
            await sess.close()
        elif sess.session_id in self._sessions:
            self._ensure_reaper()
            self._evict_excess_user_sessions(user_id=sess.user_id, keep_id=sess.session_id)

    async def close_session(self, session_id: str) -> bool:
        sess = self._sessions.get(session_id)
        if sess is None:
            return False
        await sess.close()
        return True

    def unregister_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)


class BrowserSession:
    """SSRF-guarded interactive BrowserContext + Page supporting live frames & user takeover."""

    def __init__(self, manager: BrowserManager, locale: str = "zh-CN", user_id: str = "") -> None:
        self.session_id: str = uuid.uuid4().hex
        self.user_id: str = user_id
        self.viewport_width: int = DEFAULT_VIEWPORT_WIDTH
        self.viewport_height: int = DEFAULT_VIEWPORT_HEIGHT
        self.in_agent_turn: bool = True
        self.closed: bool = False

        self.paused_by_user: bool = False
        self.user_modified_since_agent: bool = False
        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._page_lock = asyncio.Lock()

        self.latest_frame: Optional[bytes] = None
        self.latest_frame_seq: int = 0
        self.latest_url: str = ""
        self.latest_title: str = ""
        self.last_activity_at: float = time.time()

        self._manager = manager
        self._locale = LOCALE_MAP.get(locale, "zh-CN")
        self._context: Any = None
        self._page: Any = None
        self._acquired_slot = False
        self._host_safety_cache: Dict[Tuple[str, int], bool] = {}
        self._timeout_ms = int(getattr(settings, "BROWSER_ACTION_TIMEOUT_MS", 25000))

    def touch(self) -> None:
        self.last_activity_at = time.time()

    def has_open_page(self) -> bool:
        return self._page is not None and not self._page.is_closed() and not self.closed

    def pause_for_user(self) -> None:
        """Pause AI agent actions so the human user can interact freely."""
        self.paused_by_user = True
        self._resume_event.clear()
        self.touch()

    def resume_for_agent(self) -> None:
        """Hand control back to the AI agent."""
        self.paused_by_user = False
        self._resume_event.set()
        self.touch()

    async def wait_if_paused(self, timeout: float = 300.0) -> None:
        """Wait while the user has taken over control of this browser session."""
        if not self.paused_by_user:
            return
        try:
            await asyncio.wait_for(self._resume_event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            self.resume_for_agent()

    def get_state(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "url": self.latest_url or (self._page.url if self.has_open_page() else ""),
            "title": self.latest_title,
            "viewport_width": self.viewport_width,
            "viewport_height": self.viewport_height,
            "paused_by_user": self.paused_by_user,
            "in_agent_turn": self.in_agent_turn,
            "frame_seq": self.latest_frame_seq,
            "active": self.has_open_page(),
            "closed": self.closed,
            "idle_ttl_seconds": int(getattr(settings, "BROWSER_SESSION_IDLE_TTL_SECONDS", 180)),
        }

    async def _ensure_page(self) -> Any:
        if self.closed:
            raise BrowserError("该浏览器会话已关闭。")
        if self._page is not None and not self._page.is_closed():
            return self._page

        if not self._acquired_slot:
            sem = self._manager._get_semaphore()
            try:
                await asyncio.wait_for(sem.acquire(), timeout=15.0)
                self._acquired_slot = True
            except asyncio.TimeoutError as e:
                raise BrowserError("当前并发浏览器会话已满，请稍后再试。") from e

        try:
            browser = await self._manager.get_browser()
            self._context = await browser.new_context(
                viewport={"width": self.viewport_width, "height": self.viewport_height},
                user_agent=DEFAULT_USER_AGENT,
                locale=self._locale,
                accept_downloads=False,
                ignore_https_errors=False,
            )
            await self._context.route("**/*", self._route_guard)
            self._page = await self._context.new_page()
            self._page.set_default_timeout(self._timeout_ms)
            self._page.set_default_navigation_timeout(self._timeout_ms)
            self.touch()
            return self._page
        except Exception:
            await self.close()
            raise

    async def _is_url_safe(self, url: str) -> bool:
        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        if scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        if not host:
            return False
        port = parsed.port or (443 if scheme == "https" else 80)
        cache_key = (host, port)
        if cache_key in self._host_safety_cache:
            return self._host_safety_cache[cache_key]
        try:
            await ensure_public_url(url, allow_http=True)
            self._host_safety_cache[cache_key] = True
            return True
        except UnsafeURLError:
            self._host_safety_cache[cache_key] = False
            return False
        except Exception:
            return False

    async def _route_guard(self, route: Any) -> None:
        req = route.request
        url = req.url or ""
        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()

        if scheme in ("data", "blob") and req.resource_type != "document":
            await route.continue_()
            return
        if url == "about:blank":
            await route.continue_()
            return

        if scheme not in ("http", "https"):
            logger.warning("Blocked non-HTTP browser request: %s", url[:160])
            await route.abort("blockedbyclient")
            return

        if not await self._is_url_safe(url):
            logger.warning("Blocked unsafe/internal browser request (SSRF guard): %s", url[:160])
            await route.abort("blockedbyclient")
            return

        await route.continue_()

    async def _settle(self, page: Any, wait_ms: int = 800) -> None:
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass
        try:
            await page.wait_for_load_state("networkidle", timeout=2500)
        except Exception:
            pass
        if wait_ms > 0:
            await asyncio.sleep(wait_ms / 1000.0)

    def _format_elements_brief(self, elements: List[Dict[str, Any]]) -> str:
        lines: List[str] = []
        for el in elements:
            tag = el.get("tag", "")
            el_type = f" type={el['type']}" if el.get("type") else ""
            text = el.get("text") or el.get("placeholder") or ""
            href = f" -> {el['href']}" if el.get("href") else ""
            lines.append(f"[{el['id']}] <{tag}{el_type}> {text}{href}".strip())
        return "\n".join(lines)

    async def capture_live_frame(self, quality: int = 62) -> Tuple[bytes, Dict[str, Any]]:
        """Capture and cache a live viewport JPEG frame for frontend preview & interactive view."""
        async with self._page_lock:
            if not self.has_open_page():
                if self.latest_frame is not None:
                    return self.latest_frame, self.get_state()
                raise BrowserError("当前尚未打开任何网页。")
            img_bytes = await self._page.screenshot(
                type="jpeg",
                quality=max(30, min(int(quality), 90)),
                full_page=False,
                timeout=12000,
            )
            try:
                title = await self._page.title()
            except Exception:
                title = self.latest_title
            self.latest_frame = img_bytes
            self.latest_frame_seq += 1
            self.latest_url = self._page.url or self.latest_url
            self.latest_title = title or self.latest_title
            self.touch()
            return img_bytes, self.get_state()

    def build_frame_event_payload(self, img_bytes: bytes, meta: Dict[str, Any]) -> Dict[str, Any]:
        b64 = base64.b64encode(img_bytes).decode("ascii")
        return {
            "type": "browser_frame",
            "session_id": self.session_id,
            "url": meta.get("url") or self.latest_url,
            "title": meta.get("title") or self.latest_title,
            "frame_seq": meta.get("frame_seq", self.latest_frame_seq),
            "paused_by_user": self.paused_by_user,
            "in_agent_turn": self.in_agent_turn,
            "viewport_width": self.viewport_width,
            "viewport_height": self.viewport_height,
            "preview_data_url": f"data:image/jpeg;base64,{b64}",
        }

    # ── AI Agent Actions ─────────────────────────────────────────────────────

    async def snapshot(self, max_text_chars: int = 5500, max_elements: int = 60) -> Dict[str, Any]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("当前尚未打开任何网页，请先调用 browser_open 打开一个网址。")

            data = await self._page.evaluate(
                SNAPSHOT_JS,
                {"maxElements": max_elements, "maxTextChars": max_text_chars},
            )
            url = data.get("url", "")
            title = data.get("title", "")
            raw_text = data.get("text", "")
            elements = data.get("elements") or []
            captcha_detected = _detect_captcha(title, raw_text)

            self.latest_url = url or self.latest_url
            self.latest_title = title or self.latest_title
            self.touch()

            safe_text = sanitize_untrusted_content(
                raw_text,
                source_type="webpage",
                source_name=url or "page",
            )

            result: Dict[str, Any] = {
                "url": url,
                "title": title,
                "scroll": {
                    "y": data.get("scrollY", 0),
                    "total_height": data.get("scrollHeight", 0),
                    "viewport_height": data.get("viewportHeight", 800),
                },
                "interactive_elements_count": len(elements),
                "interactive_elements": self._format_elements_brief(elements),
                "page_text": safe_text,
                "text_truncated": bool(data.get("textTruncated")),
            }
            if captcha_detected:
                result["captcha_detected"] = True
                result["notice"] = (
                    "检测到该页面存在人机验证/反爬拦截（CAPTCHA / Turnstile）。"
                    "请勿尝试绕过，提示用户可以直接点击聊天中的浏览器预览画面接管操作完成验证，或更换其他来源。"
                )
            return result

    async def open_url(self, url: str) -> Dict[str, Any]:
        target = normalize_target_url(url)
        try:
            await ensure_public_url(target, allow_http=True)
        except UnsafeURLError as e:
            raise BrowserError(f"出于安全限制，无法访问该网址：{e}") from e

        async with self._page_lock:
            page = await self._ensure_page()
            try:
                await page.goto(target, wait_until="domcontentloaded", timeout=self._timeout_ms)
            except Exception as e:
                raise BrowserError(f"打开网页失败 ({target}): {e}") from e

            await self._settle(page, wait_ms=900)

            final_url = page.url or ""
            if final_url.startswith(("http://", "https://")) and not await self._is_url_safe(final_url):
                await page.goto("about:blank")
                raise BrowserError("网页重定向到了受限制的内网/非公开地址，已自动拦截。")

        return await self.snapshot()

    async def _locate_unlocked(self, element_id: Optional[int], text: Optional[str], selector: Optional[str]) -> Any:
        if not self.has_open_page():
            raise BrowserError("当前尚未打开任何网页，请先调用 browser_open。")
        if element_id is not None:
            loc = self._page.locator(f'[data-apiapia-id="{int(element_id)}"]').first
            if await loc.count() > 0:
                return loc
            raise BrowserError(
                f"未找到编号为 [{element_id}] 的页面元素（页面可能已刷新，请先调用 browser_snapshot 获取最新编号）。"
            )
        if selector:
            loc = self._page.locator(selector).first
            if await loc.count() > 0:
                return loc
            raise BrowserError(f"未找到匹配选择器 `{selector}` 的元素。")
        if text:
            loc = self._page.get_by_text(text, exact=False).first
            if await loc.count() > 0:
                return loc
            raise BrowserError(f"未在当前页面找到包含文字 `{text}` 的可点击元素。")
        raise BrowserError("请提供 element_id、text 或 selector 中的至少一个参数。")

    async def click(
        self,
        element_id: Optional[int] = None,
        text: Optional[str] = None,
        selector: Optional[str] = None,
    ) -> Dict[str, Any]:
        async with self._page_lock:
            loc = await self._locate_unlocked(element_id=element_id, text=text, selector=selector)
            assert self._context is not None and self._page is not None

            existing_pages = list(self._context.pages)
            try:
                await loc.scroll_into_view_if_needed(timeout=5000)
            except Exception:
                pass

            try:
                await loc.click(timeout=10000)
            except Exception:
                try:
                    await loc.click(timeout=8000, force=True)
                except Exception as e:
                    raise BrowserError(f"点击元素失败: {e}") from e

            await asyncio.sleep(0.5)
            new_pages = [p for p in self._context.pages if p not in existing_pages and not p.is_closed()]
            if new_pages:
                target_page = new_pages[-1]
                target_page.set_default_timeout(self._timeout_ms)
                target_page.set_default_navigation_timeout(self._timeout_ms)
                self._page = target_page

            await self._settle(self._page, wait_ms=700)
            final_url = self._page.url or ""
            if final_url.startswith(("http://", "https://")) and not await self._is_url_safe(final_url):
                await self._page.goto("about:blank")
                raise BrowserError("点击后跳转到了受限制的内网地址，已自动拦截。")

        return await self.snapshot()

    async def type_text(
        self,
        text: str,
        element_id: Optional[int] = None,
        selector: Optional[str] = None,
        press_enter: bool = True,
        clear_first: bool = True,
    ) -> Dict[str, Any]:
        async with self._page_lock:
            loc = await self._locate_unlocked(element_id=element_id, text=None, selector=selector)
            assert self._page is not None

            try:
                await loc.scroll_into_view_if_needed(timeout=5000)
            except Exception:
                pass

            try:
                if clear_first:
                    await loc.fill(text, timeout=10000)
                else:
                    await loc.click(timeout=8000)
                    await loc.type(text, delay=20, timeout=10000)
                if press_enter:
                    await loc.press("Enter", timeout=8000)
            except Exception as e:
                raise BrowserError(f"输入文字失败: {e}") from e

            await self._settle(self._page, wait_ms=900)

        return await self.snapshot()

    async def scroll(self, direction: str = "down", amount: int = 700) -> Dict[str, Any]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("当前尚未打开任何网页，请先调用 browser_open。")

            dir_lower = (direction or "down").lower().strip()
            px = max(100, min(int(amount or 700), 3000))
            if dir_lower == "up":
                await self._page.evaluate(f"window.scrollBy(0, -{px})")
            elif dir_lower == "top":
                await self._page.evaluate("window.scrollTo(0, 0)")
            elif dir_lower == "bottom":
                await self._page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            else:
                await self._page.evaluate(f"window.scrollBy(0, {px})")

            await asyncio.sleep(0.45)

        return await self.snapshot()

    async def go_back(self) -> Dict[str, Any]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("当前尚未打开任何网页。")
            try:
                await self._page.go_back(wait_until="domcontentloaded", timeout=15000)
            except Exception as e:
                raise BrowserError(f"返回上一页失败: {e}") from e
            await self._settle(self._page, wait_ms=600)

        return await self.snapshot()

    async def screenshot(self, full_page: bool = False) -> Tuple[bytes, Dict[str, Any]]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("当前尚未打开任何网页，无法截屏。")
            try:
                img_bytes = await self._page.screenshot(
                    type="jpeg",
                    quality=78,
                    full_page=bool(full_page),
                    timeout=15000,
                )
                title = await self._page.title()
                self.latest_url = self._page.url or self.latest_url
                self.latest_title = title or self.latest_title
                self.touch()
                return img_bytes, {"url": self.latest_url, "title": self.latest_title}
            except Exception as e:
                raise BrowserError(f"网页截屏失败: {e}") from e

    # ── Interactive Human Takeover Actions ───────────────────────────────────

    async def user_click(self, x: float, y: float, double_click: bool = False) -> Tuple[bytes, Dict[str, Any]]:
        cx = max(0.0, min(float(x), float(self.viewport_width - 1)))
        cy = max(0.0, min(float(y), float(self.viewport_height - 1)))
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            existing_pages = list(self._context.pages)
            if double_click:
                await self._page.mouse.dblclick(cx, cy)
            else:
                await self._page.mouse.click(cx, cy)
            await asyncio.sleep(0.35)
            new_pages = [p for p in self._context.pages if p not in existing_pages and not p.is_closed()]
            if new_pages:
                target_page = new_pages[-1]
                target_page.set_default_timeout(self._timeout_ms)
                target_page.set_default_navigation_timeout(self._timeout_ms)
                self._page = target_page
            await self._settle(self._page, wait_ms=250)
            final_url = self._page.url or ""
            if final_url.startswith(("http://", "https://")) and not await self._is_url_safe(final_url):
                await self._page.goto("about:blank")
                raise BrowserError("点击后跳转到了受限制的内网地址，已自动拦截。")
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_type(self, text: str, press_enter: bool = False) -> Tuple[bytes, Dict[str, Any]]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            if text:
                await self._page.keyboard.type(text, delay=15)
            if press_enter:
                await self._page.keyboard.press("Enter")
                await self._settle(self._page, wait_ms=450)
            else:
                await asyncio.sleep(0.15)
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_press(self, key: str) -> Tuple[bytes, Dict[str, Any]]:
        clean_key = (key or "").strip()
        if clean_key not in ALLOWED_USER_KEYS:
            raise BrowserError(f"不支持的按键: {clean_key}")
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            await self._page.keyboard.press(clean_key)
            await asyncio.sleep(0.25)
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_scroll(self, delta_x: int = 0, delta_y: int = 450) -> Tuple[bytes, Dict[str, Any]]:
        dx = max(-2000, min(int(delta_x or 0), 2000))
        dy = max(-2500, min(int(delta_y or 0), 2500))
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            await self._page.mouse.wheel(dx, dy)
            await asyncio.sleep(0.25)
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_navigate(self, url: str) -> Tuple[bytes, Dict[str, Any]]:
        target = normalize_target_url(url)
        try:
            await ensure_public_url(target, allow_http=True)
        except UnsafeURLError as e:
            raise BrowserError(f"出于安全限制，无法访问该网址：{e}") from e
        async with self._page_lock:
            page = await self._ensure_page()
            await page.goto(target, wait_until="domcontentloaded", timeout=self._timeout_ms)
            await self._settle(page, wait_ms=600)
            final_url = page.url or ""
            if final_url.startswith(("http://", "https://")) and not await self._is_url_safe(final_url):
                await page.goto("about:blank")
                raise BrowserError("网页重定向到了受限制的内网地址，已自动拦截。")
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_back(self) -> Tuple[bytes, Dict[str, Any]]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            try:
                await self._page.go_back(wait_until="domcontentloaded", timeout=15000)
            except Exception:
                pass
            await self._settle(self._page, wait_ms=350)
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_forward(self) -> Tuple[bytes, Dict[str, Any]]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            try:
                await self._page.go_forward(wait_until="domcontentloaded", timeout=15000)
            except Exception:
                pass
            await self._settle(self._page, wait_ms=350)
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def user_reload(self) -> Tuple[bytes, Dict[str, Any]]:
        async with self._page_lock:
            if not self.has_open_page():
                raise BrowserError("该浏览器会话已关闭或尚未打开页面。")
            await self._page.reload(wait_until="domcontentloaded", timeout=20000)
            await self._settle(self._page, wait_ms=450)
            self.user_modified_since_agent = True
        return await self.capture_live_frame(quality=65)

    async def close(self) -> None:
        self.closed = True
        self.in_agent_turn = False
        self.paused_by_user = False
        self._resume_event.set()
        self._manager.unregister_session(self.session_id)

        if self._context is not None:
            try:
                await self._context.close()
            except Exception:
                pass
            self._context = None
            self._page = None
        if self._acquired_slot:
            try:
                self._manager._get_semaphore().release()
            except Exception:
                pass
            self._acquired_slot = False


#: Process-wide shared Playwright Chromium manager.
browser_manager = BrowserManager()
