"""Opt-in daily heartbeat with persistent PostgreSQL deduplication.

No contact discovery, silence monitoring, shell, or emergency escalation.
"""
import asyncio
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from agent_research import research_and_review

TZ = ZoneInfo("Europe/Istanbul")
DEFAULT_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")


def _connect():
    from memory import baglanti_ac
    return baglanti_ac()


def init_autonomy():
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS lain_autonomy_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                mode TEXT NOT NULL CHECK (mode IN ('off','checkin','research')),
                topic TEXT NOT NULL DEFAULT '',
                revision BIGINT NOT NULL DEFAULT 0
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS lain_autonomy_runs (
                local_day DATE PRIMARY KEY,
                status TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        cur.execute("""
            INSERT INTO lain_autonomy_config(id, mode)
            VALUES (1, 'off') ON CONFLICT (id) DO NOTHING
        """)


def set_mode(mode, topic=""):
    if mode not in {"off", "checkin", "research"}:
        raise ValueError("Invalid mode")
    topic = topic.strip()
    if mode == "research" and not 1 <= len(topic) <= 500:
        raise ValueError("Konu 1-500 karakter olmalı.")
    if mode != "research":
        topic = ""
    init_autonomy()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            UPDATE lain_autonomy_config
            SET mode=%s, topic=%s, revision=revision+1 WHERE id=1
        """, (mode, topic))


def get_status():
    init_autonomy()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT mode, topic FROM lain_autonomy_config WHERE id=1")
        mode, topic = cur.fetchone()
        cur.execute("""
            SELECT local_day, status FROM lain_autonomy_runs
            ORDER BY local_day DESC LIMIT 1
        """)
        return mode, topic, cur.fetchone()


def in_window(now):
    # 18:00-22:59 local time, once per local calendar day.
    return 18 <= now.astimezone(TZ).hour < 23


def claim(now):
    if not in_window(now):
        return None
    day = now.astimezone(TZ).date()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT mode, topic, revision FROM lain_autonomy_config
            WHERE id=1 FOR UPDATE
        """)
        mode, topic, revision = cur.fetchone()
        if mode == "off":
            return None
        cur.execute("""
            INSERT INTO lain_autonomy_runs(local_day, status)
            VALUES (%s, 'claimed') ON CONFLICT DO NOTHING
            RETURNING local_day
        """, (day,))
        if cur.fetchone() is None:
            return None
        return day, mode, topic, revision


def still_enabled(revision):
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT mode <> 'off' AND revision=%s
            FROM lain_autonomy_config WHERE id=1
        """, (revision,))
        return bool(cur.fetchone()[0])


def finish(day, status):
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            UPDATE lain_autonomy_runs SET status=%s WHERE local_day=%s
        """, (status, day))


async def heartbeat(bot, chat_id, client, models=DEFAULT_MODELS, now=None):
    now = now or datetime.now(TZ)
    if not in_window(now):
        return "outside_window"
    await asyncio.to_thread(init_autonomy)
    job = await asyncio.to_thread(claim, now)
    if job is None:
        return "off_or_already_claimed"
    day, mode, topic, revision = job
    try:
        if mode == "checkin":
            message = "Günün nasıl geçti? Müsait olduğunda anlatırsın. 🌙"
        else:
            if client is None:
                raise RuntimeError("Research client missing")
            result = await research_and_review(topic, client, models)
            message = "🔎 Günlük araştırma\n\n" + result.format()
        # Recheck opt-in before sending. A disable during an in-flight send
        # cannot cancel a request already accepted by Telegram.
        if not await asyncio.to_thread(still_enabled, revision):
            await asyncio.to_thread(finish, day, "cancelled")
            return "cancelled"
        # Single Telegram send, bounded length, no retries after a claim.
        # Retain the claim even on ambiguous network errors to avoid duplicates.
        if len(message) > 3900:
            message = message[:3899] + "…"
        await bot.send_message(chat_id=chat_id, text=message)
        await asyncio.to_thread(finish, day, "sent")
        return "sent"
    except Exception as exc:
        await asyncio.to_thread(finish, day, "failed")
        print(f"Heartbeat failed: {type(exc).__name__}")
        return "failed"


async def main():
    from dotenv import load_dotenv
    load_dotenv()
    if os.getenv("LAIN_AUTONOMOUS_ENABLED") != "1":
        print("Heartbeat disabled.")
        return
    raw_id = os.getenv("ALLOWED_TELEGRAM_USER_ID", "")
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not raw_id.isdigit() or int(raw_id) <= 0 or not token:
        raise SystemExit("Required Telegram credentials are missing.")
    if not os.getenv("DATABASE_URL"):
        raise SystemExit("DATABASE_URL missing.")
    from telegram import Bot
    client = None
    if os.getenv("GEMINI_API_KEY"):
        from google import genai
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    models = tuple(x.strip() for x in os.getenv(
        "LAIN_RESEARCH_MODELS", ",".join(DEFAULT_MODELS)
    ).split(",") if x.strip())
    try:
        async with Bot(token) as bot:
            result = await heartbeat(bot, int(raw_id), client, models)
        print("Heartbeat status:", result)
        if result == "failed":
            raise SystemExit(1)
    finally:
        if client is not None:
            await client.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())
