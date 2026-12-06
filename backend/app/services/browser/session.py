"""Safe headless Playwright browser manager and per-turn isolated browser sessions."""

import asyncio
import importlib.util
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.core.config import settings
from app.core.net import UnsafeURLError, ensure_public_url
from app.services.context_manager import sanitize_untrusted_content

logger = logging.getLogger("browser_service")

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

# Read-only DOM inspection script that indexes visible interactive elements
# with temporary data-apiapia-id attributes and extracts readable page text.
SNAPSHOT_JS = r"""
({ maxElements, maxTextChars }) => {
  // Clear stale markers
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
    // Skip empty non-input links/buttons
    if (!text && tag !== 'input' && tag !== 'textarea' && tag !== 'select') return;
    candidates.push({ el, inViewport, top: rect.top, tag, text });
  });

  // Prioritize interactive elements visible in/near the viewport first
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
    """Lazy-initialized shared Chromium process with concurrency capping."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._playwright: Any = None
        self._browser: Any = None
        self._semaphore: Optional[asyncio.Semaphore] = None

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
        async with self._lock:
            await self._close_locked()
        logger.info("Playwright browser manager shut down.")

    def create_session(self, locale: str = "zh-CN") -> "BrowserSession":
        return BrowserSession(self, locale=locale)


class BrowserSession:
    """Ephemeral, SSRF-guarded BrowserContext + Page scoped to a single chat turn."""

    def __init__(self, manager: BrowserManager, locale: str = "zh-CN") -> None:
        self._manager = manager
        self._locale = LOCALE_MAP.get(locale, "zh-CN")
        self._context: Any = None
        self._page: Any = None
        self._acquired_slot = False
        self._host_safety_cache: Dict[Tuple[str, int], bool] = {}
        self._timeout_ms = int(getattr(settings, "BROWSER_ACTION_TIMEOUT_MS", 25000))

    async def _ensure_page(self) -> Any:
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
                viewport={"width": 1280, "height": 800},
                user_agent=DEFAULT_USER_AGENT,
                locale=self._locale,
                accept_downloads=False,
                ignore_https_errors=False,
            )
            await self._context.route("**/*", self._route_guard)
            self._page = await self._context.new_page()
            self._page.set_default_timeout(self._timeout_ms)
            self._page.set_default_navigation_timeout(self._timeout_ms)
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

        # Allow inline data/blob subresources (never top-level documents)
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

    async def snapshot(self, max_text_chars: int = 5500, max_elements: int = 60) -> Dict[str, Any]:
        if self._page is None or self._page.is_closed():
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
                "请勿尝试绕过，直接如实告知用户该网站需要人工验证，并建议换其他来源或由用户自行打开。"
            )
        return result

    async def open_url(self, url: str) -> Dict[str, Any]:
        target = normalize_target_url(url)
        try:
            await ensure_public_url(target, allow_http=True)
        except UnsafeURLError as e:
            raise BrowserError(f"出于安全限制，无法访问该网址：{e}") from e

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

    async def _locate(self, element_id: Optional[int], text: Optional[str], selector: Optional[str]) -> Any:
        if self._page is None or self._page.is_closed():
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
        loc = await self._locate(element_id=element_id, text=text, selector=selector)
        assert self._context is not None and self._page is not None

        existing_pages = list(self._context.pages)
        try:
            await loc.scroll_into_view_if_needed(timeout=5000)
        except Exception:
            pass

        try:
            await loc.click(timeout=10000)
        except Exception:
            # Fallback to force click for custom styled overlays/links
            try:
                await loc.click(timeout=8000, force=True)
            except Exception as e:
                raise BrowserError(f"点击元素失败: {e}") from e

        await asyncio.sleep(0.5)
        # If click opened a new tab, follow it safely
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
        loc = await self._locate(element_id=element_id, text=None, selector=selector)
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
        if self._page is None or self._page.is_closed():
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
        if self._page is None or self._page.is_closed():
            raise BrowserError("当前尚未打开任何网页。")
        try:
            await self._page.go_back(wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            raise BrowserError(f"返回上一页失败: {e}") from e
        await self._settle(self._page, wait_ms=600)
        return await self.snapshot()

    async def screenshot(self, full_page: bool = False) -> Tuple[bytes, Dict[str, Any]]:
        if self._page is None or self._page.is_closed():
            raise BrowserError("当前尚未打开任何网页，无法截屏。")
        try:
            img_bytes = await self._page.screenshot(
                type="jpeg",
                quality=78,
                full_page=bool(full_page),
                timeout=15000,
            )
            title = await self._page.title()
            return img_bytes, {"url": self._page.url or "", "title": title or ""}
        except Exception as e:
            raise BrowserError(f"网页截屏失败: {e}") from e

    async def close(self) -> None:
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
