"""REST API for live browser preview frames and human takeover interactions."""

import base64
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from app.api.v1.deps import get_current_user, get_current_user_allow_query_token
from app.models.user import User
from app.services.browser import BrowserError, BrowserSession, browser_manager

router = APIRouter(prefix="/browser", tags=["browser"])


class BrowserActionRequest(BaseModel):
    action: Literal[
        "click",
        "dblclick",
        "type",
        "press",
        "scroll",
        "goto",
        "back",
        "forward",
        "reload",
    ]
    x: Optional[float] = None
    y: Optional[float] = None
    text: Optional[str] = Field(default=None, max_length=2000)
    press_enter: bool = False
    key: Optional[str] = Field(default=None, max_length=32)
    delta_x: int = 0
    delta_y: int = 450
    url: Optional[str] = Field(default=None, max_length=2048)


def _require_owned_session(session_id: str, user: User) -> BrowserSession:
    sess = browser_manager.get_session(session_id)
    if sess is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Browser session expired or not found",
        )
    if sess.user_id != user.id and not getattr(user, "is_superuser", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this browser session",
        )
    return sess


@router.get("/sessions/{session_id}")
async def get_browser_session_state(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    sess = _require_owned_session(session_id, current_user)
    sess.touch()
    return sess.get_state()


@router.get("/sessions/{session_id}/frame")
async def get_browser_session_frame(
    session_id: str,
    fresh: int = Query(default=1, ge=0, le=1),
    current_user: User = Depends(get_current_user_allow_query_token),
):
    """Return the latest JPEG frame of an active browser session."""
    sess = _require_owned_session(session_id, current_user)
    try:
        if fresh or sess.latest_frame is None:
            img_bytes, _ = await sess.capture_live_frame(quality=62)
        else:
            img_bytes = sess.latest_frame
    except BrowserError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return Response(
        content=img_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/sessions/{session_id}/takeover")
async def takeover_browser_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    """Pause the AI agent so the user can directly interact with the browser."""
    sess = _require_owned_session(session_id, current_user)
    sess.pause_for_user()
    return sess.get_state()


@router.post("/sessions/{session_id}/resume")
async def resume_browser_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    """Hand browser control back to the AI agent."""
    sess = _require_owned_session(session_id, current_user)
    sess.resume_for_agent()
    return sess.get_state()


@router.post("/sessions/{session_id}/action")
async def perform_browser_action(
    session_id: str,
    payload: BrowserActionRequest,
    current_user: User = Depends(get_current_user),
):
    """Execute one remote mouse/keyboard/navigation action and immediately return the fresh frame."""
    sess = _require_owned_session(session_id, current_user)
    # Automatically pause AI if user directly starts interacting mid-run
    if sess.in_agent_turn and not sess.paused_by_user:
        sess.pause_for_user()

    try:
        act = payload.action
        if act == "click":
            if payload.x is None or payload.y is None:
                raise BrowserError("点击操作需要坐标 x 和 y")
            img_bytes, state = await sess.user_click(payload.x, payload.y, double_click=False)
        elif act == "dblclick":
            if payload.x is None or payload.y is None:
                raise BrowserError("双击操作需要坐标 x 和 y")
            img_bytes, state = await sess.user_click(payload.x, payload.y, double_click=True)
        elif act == "type":
            img_bytes, state = await sess.user_type(payload.text or "", press_enter=payload.press_enter)
        elif act == "press":
            img_bytes, state = await sess.user_press(payload.key or "")
        elif act == "scroll":
            img_bytes, state = await sess.user_scroll(payload.delta_x, payload.delta_y)
        elif act == "goto":
            img_bytes, state = await sess.user_navigate(payload.url or "")
        elif act == "back":
            img_bytes, state = await sess.user_back()
        elif act == "forward":
            img_bytes, state = await sess.user_forward()
        elif act == "reload":
            img_bytes, state = await sess.user_reload()
        else:
            raise BrowserError(f"未知操作: {act}")
    except BrowserError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    b64 = base64.b64encode(img_bytes).decode("ascii")
    return {
        **state,
        "frame_data_url": f"data:image/jpeg;base64,{b64}",
    }


@router.delete("/sessions/{session_id}")
async def close_browser_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
):
    sess = _require_owned_session(session_id, current_user)
    await sess.close()
    return {"ok": True, "session_id": session_id}
