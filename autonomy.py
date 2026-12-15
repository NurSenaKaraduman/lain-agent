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


def describe_status(mode, last):
    labels = {"off": "kapalı", "checkin": "günlük check-in", "research": "günlük araştırma"}
    status = labels.get(mode, "bilinmiyor")
    latest = f"{last[0].isoformat()} — {last[1]}" if last else "Henüz kayıt yok"
    return f"Mod: {status}\nSon çalışma: {latest}"


def capability_context():
    # Read actual shared state, not a model's recollection.
    base = (
        "Lain, GitHub Actions üzerinde bağımsız heartbeat çalıştırabilen bir Telegram ajanıdır. "
        "Bu mekanizma normal sohbetten ayrıdır ve Render uyurken de çalışabilir. "
        "Türkiye saatiyle 18.17, 20.17 ve 22.17 için planlanmıştır; "
        "gecikmeler olabilir, günde en fazla bir gönderim denenir. "
        "Scheduler'ın şu an çalışıp çalışmadığını bu sohbet doğrudan ölçemez. "
        "Kullanıcı /otonomac, /otonomkapat ve /otonomdurum ile kontrol eder. "
        "Sessizlik acil durum değildir; dış kişilere veya kurumlara ulaşılmaz. "
        "Researcher ve Reviewer /arastir komutuyla çalışır. "
        "Spotify verileri ayrı araçla gösterilir; Claude/GPT ancak ayrıca etkinleştirilirse kullanılabilir."
    )
    try:
        mode, _, last = get_status()
        return base + "\nVeritabanından okunan gerçek durum:\n" + describe_status(mode, last)
    except Exception as exc:
        print("Autonomy status unavailable:", type(exc).__name__)
        return base + "\nAnlık görev durumu okunamadı; gönderim yapıldığını varsayma."


def record_delivery(day, message):
    # Persist the delivery status and conversation entry in one transaction.
    # Never retry Telegram delivery if this transaction fails.
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""
            UPDATE lain_autonomy_runs SET status='sent' WHERE local_day=%s
        """, (day,))
        cur.execute("""
            INSERT INTO messages(role, content, created_at)
            VALUES (%s, %s, %s)
        """, ("assistant", "[Otonom olarak gönderilen mesaj] " + message,
              datetime.now(TZ).isoformat()))


async def compose_checkin(client, models, day):
    # Do not read private conversation history in the external runner.
    # Generate one optional neutral, low-pressure greeting with a fixed fallback.
    fallback = "Günün nasıl geçti? Müsait olduğunda anlatırsın. 🌙"
    if client is None:
        return fallback
    try:
        from google.genai import types
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=next(iter(models)),
                contents=f"Türkiye'de tarih {day.isoformat()}. Türkçe kısa bir akşam selamı yaz.",
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "Lain adlı kişisel asistanın olarak tek cümlelik doğal bir selam yaz. "
                        "Kullanıcının ne yaptığını, ruh halini veya sessizliğini varsayma. "
                        "Baskı, suçluluk, acil durum, romantik bağımlılık veya cevap talebi oluşturma. "
                        "Soru sormak zorunda değilsin. En fazla 180 karakter."
                    ),
                    max_output_tokens=160,
                ),
            ), timeout=20,
        )
        answer = (response.text or "").strip()
        return answer if 0 < len(answer) <= 180 else fallback
    except Exception as exc:
        print("Check-in generation fallback:", type(exc).__name__)
        return fallback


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
            message = await compose_checkin(client, models, day)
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
        try:
            await asyncio.to_thread(record_delivery, day, message)
        except Exception as exc:
            print("Delivery memory unavailable:", type(exc).__name__)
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
