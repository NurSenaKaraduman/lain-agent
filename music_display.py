"""Spotify data display, deliberately isolated from language model calls."""
import re
import unicodedata
from urllib.parse import urlparse


def spotify_intent(message):
    text = unicodedata.normalize("NFKD", message.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("ı", "i")
    text = " ".join(re.findall(r"[a-z0-9]+", text))
    if "spotify" in text or "spoti" in text:
        if any(k in text for k in ("analiz", "favori", "en cok", "top ", "muzik zevk", "istatistik")):
            return "top"
        if any(k in text for k in ("ne dinli", "ne cal", "su an", "hangi sarki")):
            return "now"
        if any(k in text for k in ("son dinle", "gecmis", "son sarki")):
            return "recent"
    if re.search(r"\b(su an |simdi )?(ne dinliyorum|ne dinledigimi gorebiliyor musun|hangi sarkiyi dinliyorum)\b", text):
        return "now"
    if "en cok dinledi" in text or "muzik zevkim nasil" in text:
        return "top"
    return None


def _link(value):
    if isinstance(value, str):
        url = urlparse(value)
        if url.scheme == "https" and url.netloc == "open.spotify.com":
            return value
    return ""


def _line(item):
    return " — ".join(str(item.get(k) or "?") for k in ("sarki", "sanatci")) + (
        "\n" + _link(item.get("url")) if _link(item.get("url")) else ""
    )


def format_now(item):
    if not item:
        return "Spotify: şu an çalan parça bulunamadı."
    state = "Çalıyor" if item.get("caliyor_mu") else "Duraklatılmış"
    return f"Spotify • {state}\n{_line(item)}"


def format_recent(items):
    if not items:
        return "Spotify: son çalınan parça bulunamadı."
    return "Spotify • Son çalınan parçalar\n\n" + "\n\n".join(_line(item) for item in items)


def format_top(data):
    labels = {"son_4_hafta": "Son 4 hafta", "son_6_ay": "Son 6 ay", "uzun_donem": "Uzun dönem"}
    sections = []
    for key, label in labels.items():
        group = data.get(key, {})
        tracks = "\n".join(f"{i}. {_line(item)}" for i, item in enumerate(group.get("sarkilar", []), 1))
        artists = "\n".join(f"{i}. {a.get('ad', '?')}\n{_link(a.get('url'))}"
                             for i, a in enumerate(group.get("sanatcilar", []), 1))
        sections.append(f"{label}\nŞarkılar:\n{tracks or '-'}\nSanatçılar:\n{artists or '-'}")
    return "Spotify • Sağlanan dinleme sıralamaları\n\n" + "\n\n".join(sections)
