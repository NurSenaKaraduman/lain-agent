import unittest
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace
from autonomy import (
    heartbeat, in_window, capability_context, describe_status,
    record_delivery, compose_checkin, claim,
)
from agent_research import extract_sources

NOW = datetime(2026, 12, 15, 15, tzinfo=timezone.utc)
DAY = NOW.date()
GREETING = "Günün nasıl geçti? Müsait olduğunda anlatırsın. 🌙"


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_window_istanbul(self):
        self.assertTrue(in_window(NOW))
        self.assertFalse(in_window(datetime(2026, 12, 15, 20, tzinfo=timezone.utc)))

    async def test_outside_window_no_send(self):
        bot = AsyncMock()
        with patch("autonomy.init_autonomy") as init:
            result = await heartbeat(bot, 123, None, now=datetime(2026, 12, 15, 8, tzinfo=timezone.utc))
        self.assertEqual(result, "outside_window")
        init.assert_not_called()
        bot.send_message.assert_not_awaited()

    async def test_off_no_send(self):
        bot = AsyncMock()
        with patch("autonomy.init_autonomy"), patch("autonomy.claim", return_value=None):
            result = await heartbeat(bot, 123, None, now=NOW)
        self.assertEqual(result, "off_or_already_claimed")
        bot.send_message.assert_not_awaited()

    async def test_checkin_sends_and_records_once(self):
        bot = AsyncMock()
        with patch("autonomy.init_autonomy"), patch(
            "autonomy.claim", side_effect=[(DAY, "checkin", "", 1), None]
        ), patch("autonomy.still_enabled", return_value=True), patch(
            "autonomy.record_delivery"
        ) as record, patch("autonomy.finish") as finish:
            self.assertEqual(await heartbeat(bot, 123, None, now=NOW), "sent")
            self.assertEqual(await heartbeat(bot, 123, None, now=NOW), "off_or_already_claimed")
        bot.send_message.assert_awaited_once_with(chat_id=123, text=GREETING)
        record.assert_called_once_with(DAY, GREETING)
        finish.assert_not_called()

    async def test_cancel_no_send_or_memory(self):
        bot = AsyncMock()
        with patch("autonomy.init_autonomy"), patch(
            "autonomy.claim", return_value=(DAY, "checkin", "", 1)
        ), patch("autonomy.still_enabled", return_value=False), patch(
            "autonomy.finish"
        ) as finish, patch("autonomy.record_delivery") as record:
            self.assertEqual(await heartbeat(bot, 123, None, now=NOW), "cancelled")
        bot.send_message.assert_not_awaited()
        record.assert_not_called()
        finish.assert_called_once_with(DAY, "cancelled")

    async def test_memory_failure_does_not_resend(self):
        bot = AsyncMock()
        with patch("autonomy.init_autonomy"), patch(
            "autonomy.claim", side_effect=[(DAY, "checkin", "", 1), None]
        ), patch("autonomy.still_enabled", return_value=True), patch(
            "autonomy.record_delivery", side_effect=RuntimeError("database unavailable")
        ), patch("autonomy.finish") as finish:
            self.assertEqual(await heartbeat(bot, 123, None, now=NOW), "sent")
            self.assertEqual(await heartbeat(bot, 123, None, now=NOW), "off_or_already_claimed")
        bot.send_message.assert_awaited_once()
        finish.assert_called_once_with(DAY, "sent")

    async def test_failed_send_not_recorded_in_memory(self):
        bot = AsyncMock()
        bot.send_message.side_effect = RuntimeError("send failed")
        with patch("autonomy.init_autonomy"), patch(
            "autonomy.claim", return_value=(DAY, "checkin", "", 1)
        ), patch("autonomy.still_enabled", return_value=True), patch(
            "autonomy.record_delivery"
        ) as record, patch("autonomy.finish") as finish:
            self.assertEqual(await heartbeat(bot, 123, None, now=NOW), "failed")
        record.assert_not_called()
        finish.assert_called_once_with(DAY, "failed")
        bot.send_message.assert_awaited_once()

    def test_status_format(self):
        self.assertEqual(describe_status("checkin", (DAY, "sent")),
                         "Mod: günlük check-in\nSon çalışma: 2026-12-15 — sent")
        self.assertIn("Henüz kayıt yok", describe_status("off", None))

    def test_capabilities_read_actual_state(self):
        with patch("autonomy.get_status", return_value=("checkin", "", (DAY, "sent"))):
            context = capability_context()
        self.assertIn("GitHub Actions", context)
        self.assertIn("günlük check-in", context)
        self.assertIn("2026-12-15 — sent", context)
        self.assertIn("doğrudan ölçemez", context)

    def test_capabilities_db_failure_is_explicit(self):
        with patch("autonomy.get_status", side_effect=RuntimeError("unavailable")):
            context = capability_context()
        self.assertIn("Anlık görev durumu okunamadı", context)
        self.assertNotIn("— sent", context)

    def test_delivery_writes_status_and_assistant_message(self):
        conn, cur = MagicMock(), MagicMock()
        conn.__enter__.return_value = conn
        conn.cursor.return_value.__enter__.return_value = cur
        with patch("autonomy._connect", return_value=conn):
            record_delivery(DAY, "Deneme")
        self.assertEqual(cur.execute.call_count, 2)
        first, second = cur.execute.call_args_list
        self.assertIn("status='sent'", first.args[0])
        self.assertEqual(first.args[1], (DAY,))
        self.assertIn("INSERT INTO messages", second.args[0])
        self.assertEqual(second.args[1][:2], ("assistant", "[Otonom olarak gönderilen mesaj] Deneme"))
        conn.__exit__.assert_called_once_with(None, None, None)

    def test_duplicate_claim_rejected(self):
        conn, cur = MagicMock(), MagicMock()
        conn.__enter__.return_value = conn
        conn.cursor.return_value.__enter__.return_value = cur
        cur.fetchone.side_effect = [("checkin", "", 1), None]
        with patch("autonomy._connect", return_value=conn):
            self.assertIsNone(claim(NOW))
        self.assertIn("ON CONFLICT DO NOTHING", cur.execute.call_args.args[0])

    async def test_dynamic_greeting(self):
        generate = AsyncMock(return_value=SimpleNamespace(text="İyi akşamlar!"))
        client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
        self.assertEqual(await compose_checkin(client, ("test-model",), DAY), "İyi akşamlar!")
        generate.assert_awaited_once()
        self.assertEqual(generate.call_args.kwargs["model"], "test-model")

    async def test_dynamic_greeting_failure_fallback(self):
        generate = AsyncMock(side_effect=RuntimeError("model unavailable"))
        client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
        self.assertEqual(await compose_checkin(client, ("test-model",), DAY), GREETING)
        generate.assert_awaited_once()

    async def test_dynamic_greeting_overlong_or_empty_fallback(self):
        generate = AsyncMock(side_effect=[SimpleNamespace(text="x" * 181), SimpleNamespace(text="")])
        client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
        for _ in range(2):
            self.assertEqual(await compose_checkin(client, ("test-model",), DAY), GREETING)

    def test_only_grounded_https_sources(self):
        chunks = [SimpleNamespace(web=SimpleNamespace(title="Source", uri="https://example.org")),
                  SimpleNamespace(web=SimpleNamespace(title="Bad", uri="file:///secret"))]
        response = SimpleNamespace(candidates=[SimpleNamespace(
            grounding_metadata=SimpleNamespace(grounding_chunks=chunks))])
        self.assertEqual(extract_sources(response), (("Source", "https://example.org"),))


if __name__ == "__main__":
    unittest.main()
