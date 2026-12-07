"""Unit tests for interactive live browser session registry, takeover pause/resume, and API auth."""

import asyncio
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.v1.browser import _require_owned_session
from app.services.browser.session import BrowserError, BrowserManager, browser_manager


class TestBrowserTakeover(unittest.IsolatedAsyncioTestCase):
    async def test_pause_and_resume_gate(self):
        mgr = BrowserManager()
        sess = mgr.create_session(locale="zh-CN", user_id="u1")
        sess.pause_for_user()
        self.assertTrue(sess.paused_by_user)

        resumed = False

        async def waiter():
            nonlocal resumed
            await sess.wait_if_paused(timeout=5.0)
            resumed = True

        task = asyncio.create_task(waiter())
        await asyncio.sleep(0.05)
        self.assertFalse(resumed)

        sess.resume_for_agent()
        await asyncio.wait_for(task, timeout=2.0)
        self.assertTrue(resumed)
        self.assertFalse(sess.paused_by_user)
        await sess.close()

    async def test_release_unused_session_closes_immediately_and_reaper_cleans_idle(self):
        mgr = BrowserManager()
        s1 = mgr.create_session(user_id="u1")
        self.assertIsNotNone(mgr.get_session(s1.session_id))
        # Unused session (no open page) closes right away on release
        await mgr.release_turn_session(s1, keep_alive=True)
        self.assertTrue(s1.closed)
        self.assertIsNone(mgr.get_session(s1.session_id))

        # Idle open session reaped when past TTL
        s2 = mgr.create_session(user_id="u1")
        s2.in_agent_turn = False
        s2.last_activity_at = time.time() - 999
        reaped = await mgr.reap_idle_sessions()
        self.assertEqual(reaped, 1)
        self.assertTrue(s2.closed)
        self.assertIsNone(mgr.get_session(s2.session_id))

    async def test_user_navigate_ssrf_and_press_allowlist(self):
        mgr = BrowserManager()
        sess = mgr.create_session(user_id="u1")
        with self.assertRaises(BrowserError):
            await sess.user_navigate("http://127.0.0.1:8000/api/health")
        with self.assertRaises(BrowserError):
            await sess.user_press("Control+Shift+I")
        await sess.close()

    async def test_api_session_ownership_enforced(self):
        sess = browser_manager.create_session(user_id="owner-1")
        try:
            owner = SimpleNamespace(id="owner-1", is_superuser=False)
            stranger = SimpleNamespace(id="other-2", is_superuser=False)
            admin = SimpleNamespace(id="admin-3", is_superuser=True)

            self.assertIs(_require_owned_session(sess.session_id, owner), sess)
            self.assertIs(_require_owned_session(sess.session_id, admin), sess)

            with self.assertRaises(HTTPException) as ctx_403:
                _require_owned_session(sess.session_id, stranger)
            self.assertEqual(ctx_403.exception.status_code, 403)

            with self.assertRaises(HTTPException) as ctx_404:
                _require_owned_session("nonexistent_session_id", owner)
            self.assertEqual(ctx_404.exception.status_code, 404)
        finally:
            await sess.close()


if __name__ == "__main__":
    unittest.main()
