"""Unit tests for scheduled task time calculation, multi-channel notifier, and tool registry."""

from datetime import datetime, timezone
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.agent.tools import ToolContext, build_agent_tool_registry
from app.services.tasks.notifier import _build_webhook_payload, dispatch_notifications
from app.services.tasks.schedule import (
    compute_next_run_at,
    format_weekdays,
    parse_weekdays,
)


class TestTaskScheduleCalculation(unittest.TestCase):
    def test_interval_schedule(self):
        base = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
        nxt = compute_next_run_at(schedule_type="interval", interval_minutes=30, after=base)
        self.assertEqual(nxt, datetime(2026, 12, 6, 10, 30, tzinfo=timezone.utc))

        # Clamped minimum 5 minutes
        nxt_min = compute_next_run_at(schedule_type="interval", interval_minutes=1, after=base)
        self.assertEqual(nxt_min, datetime(2026, 12, 6, 10, 5, tzinfo=timezone.utc))

    def test_daily_schedule_same_day_and_next_day(self):
        # 2026-12-06 00:00 UTC == 08:00 Asia/Shanghai
        before_time = datetime(2026, 12, 5, 23, 30, tzinfo=timezone.utc)  # 07:30 CST
        nxt = compute_next_run_at(
            schedule_type="daily",
            schedule_time="08:00",
            tz_name="Asia/Shanghai",
            after=before_time,
        )
        self.assertEqual(nxt, datetime(2026, 12, 6, 0, 0, tzinfo=timezone.utc))

        after_time = datetime(2026, 12, 6, 0, 30, tzinfo=timezone.utc)  # 08:30 CST
        nxt2 = compute_next_run_at(
            schedule_type="daily",
            schedule_time="08:00",
            tz_name="Asia/Shanghai",
            after=after_time,
        )
        self.assertEqual(nxt2, datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc))

    def test_weekly_schedule(self):
        # 2026-12-06 is Sunday (ISO weekday 7); next Monday (1) at 09:00 CST = 2026-12-07 01:00 UTC
        sunday = datetime(2026, 12, 6, 4, 0, tzinfo=timezone.utc)
        nxt = compute_next_run_at(
            schedule_type="weekly",
            schedule_time="09:00",
            schedule_weekdays=[1, 3, 5],
            tz_name="Asia/Shanghai",
            after=sunday,
        )
        self.assertEqual(nxt, datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc))

    def test_weekdays_parsing_and_formatting(self):
        self.assertEqual(parse_weekdays("5,1,3,1,99"), [1, 3, 5])
        self.assertEqual(format_weekdays([3, 1, 5]), "1,3,5")


class TestTaskNotifierAndTools(unittest.IsolatedAsyncioTestCase):
    def test_webhook_payload_adapters(self):
        dt = _build_webhook_payload("https://oapi.dingtalk.com/robot/send?access_token=x", "Title", "Body", {})
        self.assertEqual(dt["msgtype"], "markdown")

        fs = _build_webhook_payload("https://open.feishu.cn/open-apis/bot/v2/hook/x", "Title", "Body", {})
        self.assertEqual(fs["msg_type"], "text")

        dc = _build_webhook_payload("https://discord.com/api/webhooks/1/2", "Title", "Body", {})
        self.assertIn("content", dc)

    async def test_in_app_notification_and_unsafe_webhook_blocked(self):
        added = []

        class _FakeDB:
            def add(self, obj):
                added.append(obj)

        sent, errors = await dispatch_notifications(
            db=_FakeDB(),
            user_id="u1",
            user_email="test@example.com",
            task_id="t1",
            run_id="r1",
            title="Test Task",
            body="Summary content",
            channels=["in_app", "webhook"],
            target_config={"webhook_url": "http://127.0.0.1:8000/internal"},
        )
        self.assertIn("in_app", sent)
        self.assertEqual(len(added), 1)
        self.assertIn("webhook", errors)
        self.assertNotIn("webhook", sent)

    def test_task_management_tools_disabled_inside_background_run(self):
        chat_ctx = ToolContext(user_id="u1", conversation_id="c1", allow_task_management=True)
        chat_reg = build_agent_tool_registry(chat_ctx)
        self.assertIn("create_scheduled_task", chat_reg.list_names())
        self.assertIn("list_scheduled_tasks", chat_reg.list_names())

        bg_ctx = ToolContext(user_id="u1", conversation_id="c1", allow_task_management=False)
        bg_reg = build_agent_tool_registry(bg_ctx)
        self.assertNotIn("create_scheduled_task", bg_reg.list_names())


if __name__ == "__main__":
    unittest.main()
