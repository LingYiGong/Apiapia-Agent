"""Multi-channel proactive notification dispatcher (in-app, email, webhook, Telegram, Bark)."""

import asyncio
from email.message import EmailMessage
import json
import logging
import smtplib
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.net import UnsafeURLError, ensure_public_url, get_http_client
from app.models.task import Notification

logger = logging.getLogger("task_notifier")


def _truncate_text(text: str, limit: int) -> str:
    clean = (text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 1)].rstrip() + "…"


def _send_smtp_sync(
    *,
    host: str,
    port: int,
    username: Optional[str],
    password: Optional[str],
    use_tls: bool,
    mail_from: str,
    mail_to: str,
    subject: str,
    body: str,
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = mail_to
    msg.set_content(body)

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            if username and password:
                server.login(username, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            if use_tls:
                server.starttls()
            if username and password:
                server.login(username, password)
            server.send_message(msg)


async def _send_email(to_addr: str, title: str, body: str) -> None:
    host = (settings.SMTP_HOST or "").strip()
    if not host:
        raise RuntimeError("服务端尚未配置 SMTP_HOST，无法发送邮件提醒。")
    if not to_addr or "@" not in to_addr:
        raise RuntimeError("未提供有效的收件人邮箱地址。")

    mail_from = (settings.SMTP_FROM or settings.SMTP_USER or f"noreply@{host}").strip()
    await asyncio.to_thread(
        _send_smtp_sync,
        host=host,
        port=int(settings.SMTP_PORT or 587),
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        use_tls=bool(settings.SMTP_USE_TLS),
        mail_from=mail_from,
        mail_to=to_addr.strip(),
        subject=f"[Apiapia] {title}",
        body=body,
    )


def _build_webhook_payload(url: str, title: str, body: str, meta: Dict[str, Any]) -> Dict[str, Any]:
    lower = url.lower()
    combined = f"**{title}**\n\n{_truncate_text(body, 3200)}"
    if "oapi.dingtalk.com" in lower:
        return {
            "msgtype": "markdown",
            "markdown": {"title": title, "text": f"### {title}\n\n{_truncate_text(body, 3200)}"},
        }
    if "open.feishu.cn" in lower or "open.larksuite.com" in lower:
        return {
            "msg_type": "text",
            "content": {"text": f"{title}\n\n{_truncate_text(body, 3200)}"},
        }
    if "qyapi.weixin.qq.com" in lower:
        return {
            "msgtype": "markdown",
            "markdown": {"content": f"### {title}\n{_truncate_text(body, 3200)}"},
        }
    if "discord.com/api/webhooks" in lower or "discordapp.com/api/webhooks" in lower:
        return {"content": _truncate_text(combined, 1950)}
    return {
        "title": title,
        "text": f"{title}\n\n{_truncate_text(body, 3200)}",
        "body": _truncate_text(body, 3500),
        **meta,
    }


async def _send_webhook(webhook_url: str, title: str, body: str, meta: Dict[str, Any]) -> None:
    target = (webhook_url or "").strip()
    if not target:
        raise RuntimeError("未配置 Webhook URL。")
    try:
        await ensure_public_url(target, allow_http=True)
    except UnsafeURLError as e:
        raise RuntimeError(f"Webhook 地址不安全，已拦截：{e}") from e

    payload = _build_webhook_payload(target, title, body, meta)
    client = get_http_client()
    resp = await client.post(target, json=payload, timeout=15.0)
    if resp.status_code >= 400:
        raise RuntimeError(f"Webhook 返回 HTTP {resp.status_code}: {resp.text[:200]}")


async def _send_telegram(bot_token: str, chat_id: str, title: str, body: str) -> None:
    token = (bot_token or settings.TELEGRAM_BOT_TOKEN or "").strip()
    target_chat = (chat_id or settings.TELEGRAM_CHAT_ID or "").strip()
    if not token or not target_chat:
        raise RuntimeError("未配置 Telegram Bot Token 或 Chat ID。")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    text = f"🤖 {title}\n\n{_truncate_text(body, 3800)}"
    client = get_http_client()
    resp = await client.post(
        url,
        json={"chat_id": target_chat, "text": text, "disable_web_page_preview": True},
        timeout=15.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Telegram API 返回 HTTP {resp.status_code}: {resp.text[:200]}")


async def _send_bark(bark_url: str, title: str, body: str) -> None:
    base = (bark_url or settings.BARK_URL or "").strip().rstrip("/")
    if not base:
        raise RuntimeError("未配置 Bark 推送地址。")
    try:
        await ensure_public_url(base, allow_http=True)
    except UnsafeURLError as e:
        raise RuntimeError(f"Bark 地址不安全，已拦截：{e}") from e

    client = get_http_client()
    resp = await client.post(
        base,
        json={
            "title": _truncate_text(title, 120),
            "body": _truncate_text(body, 1500),
            "group": "Apiapia",
        },
        timeout=15.0,
    )
    if resp.status_code >= 400:
        # Fallback to classic Bark GET path if server only accepts URL segments
        get_url = f"{base}/{quote(_truncate_text(title, 80), safe='')}/{quote(_truncate_text(body, 500), safe='')}"
        resp2 = await client.get(get_url, timeout=15.0)
        if resp2.status_code >= 400:
            raise RuntimeError(f"Bark 返回 HTTP {resp2.status_code}: {resp2.text[:200]}")


async def dispatch_notifications(
    *,
    db: AsyncSession,
    user_id: str,
    user_email: Optional[str],
    task_id: str,
    run_id: str,
    title: str,
    body: str,
    level: str = "success",
    channels: List[str],
    target_config: Optional[Dict[str, Any]] = None,
) -> Tuple[List[str], Dict[str, str]]:
    """Send proactive notifications across configured channels; never raises on individual channel errors."""
    cfg = target_config or {}
    sent: List[str] = []
    errors: Dict[str, str] = {}
    unique_channels = []
    for ch in channels or ["in_app"]:
        c = str(ch or "").strip().lower()
        if c and c not in unique_channels:
            unique_channels.append(c)

    meta = {"task_id": task_id, "run_id": run_id, "level": level}

    for ch in unique_channels:
        try:
            if ch == "in_app":
                db.add(
                    Notification(
                        user_id=user_id,
                        task_id=task_id,
                        run_id=run_id,
                        title=_truncate_text(title, 200),
                        body=_truncate_text(body, 4000),
                        level=level,
                        is_read=False,
                    )
                )
                sent.append("in_app")
            elif ch == "email":
                recipient = str(cfg.get("email") or user_email or "").strip()
                await _send_email(recipient, title, body)
                sent.append("email")
            elif ch == "webhook":
                webhook_url = str(cfg.get("webhook_url") or settings.DEFAULT_WEBHOOK_URL or "").strip()
                await _send_webhook(webhook_url, title, body, meta)
                sent.append("webhook")
            elif ch == "telegram":
                await _send_telegram(
                    str(cfg.get("telegram_bot_token") or ""),
                    str(cfg.get("telegram_chat_id") or ""),
                    title,
                    body,
                )
                sent.append("telegram")
            elif ch == "bark":
                await _send_bark(str(cfg.get("bark_url") or ""), title, body)
                sent.append("bark")
        except Exception as exc:
            logger.warning("Notification channel '%s' failed for task %s: %s", ch, task_id, exc)
            errors[ch] = str(exc)

    return sent, errors
