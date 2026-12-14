"""Explicitly enabled, capped optional OpenRouter second opinion.
Never call with private memory, API data, credentials or personal documents.
"""
import asyncio
import os
import math

import httpx

BASE = "https://openrouter.ai/api/v1"
MODELS = {
    "claude": "anthropic/claude-haiku-5.5",
    "gpt": "openai/gpt-5-mini",
}
MAX_KEY_LIMIT = 3.0
MAX_DAILY_USAGE = 0.10
RESERVE = 0.02
LOCK = asyncio.Lock()


class PaidAIUnavailable(RuntimeError):
    pass


def check_budget(data):
    # Refuse unlimited or resetting keys, even if the account is funded.
    def number(name):
        value = data.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise PaidAIUnavailable("Bütçe bilgisi doğrulanamadı.")
        return value
    limit = number("limit")
    remaining = number("limit_remaining")
    daily = number("usage_daily")
    if not 0 < limit <= MAX_KEY_LIMIT or data.get("limit_reset") is not None:
        raise PaidAIUnavailable("En fazla 3 USD, sıfırlanmayan API key limiti gerekli.")
    if remaining < RESERVE or daily + RESERVE > MAX_DAILY_USAGE:
        raise PaidAIUnavailable("Ücretli model bütçesi sınırına ulaşıldı.")
    return remaining


async def second_opinion(question, model="claude"):
    if model not in MODELS:
        raise PaidAIUnavailable("Model desteklenmiyor.")
    if os.getenv("LAIN_PAID_AI_ENABLED") != "1":
        raise PaidAIUnavailable("Ücretli model kapalı.")
    token = os.getenv("OPENROUTER_API_KEY")
    if not token:
        raise PaidAIUnavailable("OpenRouter anahtarı eksik.")
    question = question.strip()
    if not 1 <= len(question) <= 3000:
        raise PaidAIUnavailable("Soru 1-3000 karakter olmalı.")
    async with LOCK:
        headers = {"Authorization": f"Bearer {token}"}
        try:
            async with httpx.AsyncClient(timeout=45) as client:
                status = await client.get(BASE + "/key", headers=headers)
                status.raise_for_status()
                check_budget(status.json()["data"])
                response = await client.post(
                    BASE + "/chat/completions", headers=headers, json={
                        "model": MODELS[model],
                        "messages": [
                            {"role": "system", "content": "Kamusal veya teknik bir soruya ikinci görüş ver. Belirsizlikleri belirt. Türkçe, kısa ve somut cevapla. Araç çalıştırma."},
                            {"role": "user", "content": question},
                        ],
                        "max_tokens": 700,
                        "reasoning": {"effort": "low"},
                        "provider": {
                            "data_collection": "deny", "zdr": True,
                            "require_parameters": True, "allow_fallbacks": False,
                            "sort": "price", "max_price": {"prompt": 0.5, "completion": 2.0, "request": 0}
                        }
                    }
                )
                if response.status_code in (402, 403, 429):
                    raise PaidAIUnavailable("Bütçe, izin veya hız sınırı; ücretli çağrı tekrarlanmayacak.")
                response.raise_for_status()
                answer = response.json()["choices"][0]["message"]["content"]
                if not isinstance(answer, str) or not answer.strip():
                    raise PaidAIUnavailable("Ücretli model boş cevap verdi.")
                return answer.strip()
        except PaidAIUnavailable:
            raise
        except Exception as exc:
            print("Paid AI failed:", type(exc).__name__)
            raise PaidAIUnavailable("Ücretli model kullanılamadı; otomatik tekrar yok.") from None
