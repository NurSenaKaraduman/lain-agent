# Spotify araçları
# Spotify tools

import os
import base64

import httpx

from dotenv import load_dotenv


# .env dosyasındaki değişkenleri yükle
# Load environment variables from .env
load_dotenv()


SPOTIFY_CLIENT_ID = os.getenv(
    "SPOTIFY_CLIENT_ID"
)

SPOTIFY_CLIENT_SECRET = os.getenv(
    "SPOTIFY_CLIENT_SECRET"
)

SPOTIFY_REFRESH_TOKEN = os.getenv(
    "SPOTIFY_REFRESH_TOKEN"
)


# Yeni Spotify access token al
# Get a fresh Spotify access token
async def spotify_access_token_al():

    bilgiler = (
        f"{SPOTIFY_CLIENT_ID}:"
        f"{SPOTIFY_CLIENT_SECRET}"
    )

    encoded = base64.b64encode(
        bilgiler.encode("utf-8")
    ).decode("utf-8")

    headers = {
        "Authorization": (
            f"Basic {encoded}"
        ),
        "Content-Type": (
            "application/x-www-form-urlencoded"
        ),
    }

    data = {
        "grant_type": "refresh_token",
        "refresh_token": (
            SPOTIFY_REFRESH_TOKEN
        ),
    }

    async with httpx.AsyncClient(
        timeout=20.0
    ) as client:

        response = await client.post(
            "https://accounts.spotify.com/api/token",
            headers=headers,
            data=data,
        )

        response.raise_for_status()

        token_data = response.json()

    return token_data[
        "access_token"
    ]


# Spotify'da şu anda çalan parçayı getir
# Get the currently playing Spotify track
async def spotify_su_an_calan():

    access_token = (
        await spotify_access_token_al()
    )

    headers = {
        "Authorization": (
            f"Bearer {access_token}"
        )
    }

    async with httpx.AsyncClient(
        timeout=20.0
    ) as client:

        response = await client.get(
            "https://api.spotify.com/v1/me/player/currently-playing",
            headers=headers,
        )

    if response.status_code == 204:
        return None

    response.raise_for_status()

    veri = response.json()

    parca = veri.get(
        "item"
    )

    if not parca:
        return None

    sanatcilar = ", ".join(
        sanatci["name"]
        for sanatci in parca.get(
            "artists",
            []
        )
    )

    return {
        "sarki": parca.get(
            "name",
            "Bilinmeyen şarkı"
        ),

        "sanatci": sanatcilar,

        "album": (
            parca.get(
                "album",
                {}
            ).get(
                "name",
                "Bilinmeyen albüm"
            )
        ),

        "caliyor_mu": veri.get(
            "is_playing",
            False
        ),

        "ilerleme_ms": veri.get(
            "progress_ms"
        ),
    }