import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from autonomy import heartbeat, in_window
from agent_research import extract_sources


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_window_istanbul(self):
        self.assertTrue(in_window(datetime(2026, 12, 11, 15, tzinfo=timezone.utc)))
        self.assertFalse(in_window(datetime(2026, 12, 11, 20, tzinfo=timezone.utc)))

    async def test_off_no_send(self):
        bot = AsyncMock()
        now = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
        with patch("autonomy.init_autonomy"), patch("autonomy.claim", return_value=None):
            result = await heartbeat(bot, 123, None, now=now)
        self.assertEqual(result, "off_or_already_claimed")
        bot.send_message.assert_not_awaited()

    async def test_checkin_sends_once(self):
        bot = AsyncMock()
        now = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
        with patch("autonomy.init_autonomy"), patch(
            "autonomy.claim", side_effect=[(now.date(), "checkin", "", 1), None]
        ), patch("autonomy.still_enabled", return_value=True), patch("autonomy.finish") as done:
            self.assertEqual(await heartbeat(bot, 123, None, now=now), "sent")
            await heartbeat(bot, 123, None, now=now)
        bot.send_message.assert_awaited_once()
        done.assert_called_once_with(now.date(), "sent")

    async def test_cancel_no_send(self):
        bot = AsyncMock()
        now = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
        with patch("autonomy.init_autonomy"), patch(
            "autonomy.claim", return_value=(now.date(), "checkin", "", 1)
        ), patch("autonomy.still_enabled", return_value=False), patch("autonomy.finish"):
            self.assertEqual(await heartbeat(bot, 123, None, now=now), "cancelled")
        bot.send_message.assert_not_awaited()

    def test_only_grounded_https_sources(self):
        chunks = [SimpleNamespace(web=SimpleNamespace(title="Source", uri="https://example.org")),
                  SimpleNamespace(web=SimpleNamespace(title="Bad", uri="file:///secret"))]
        response = SimpleNamespace(candidates=[SimpleNamespace(
            grounding_metadata=SimpleNamespace(grounding_chunks=chunks))])
        self.assertEqual(extract_sources(response), (("Source", "https://example.org"),))


if __name__ == "__main__":
    unittest.main()
