# Spotify OAuth bağlantısını bir kez kurmak için yardımcı dosya
# Helper file for establishing Spotify OAuth authorization once

import os
import base64
import secrets
import urllib.parse
import webbrowser

from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

from dotenv import load_dotenv, set_key


# .env dosyasındaki değişkenleri yükle
# Load variables from the .env file
load_dotenv()


SPOTIFY_CLIENT_ID = os.getenv(
    "SPOTIFY_CLIENT_ID"
)

SPOTIFY_CLIENT_SECRET = os.getenv(
    "SPOTIFY_CLIENT_SECRET"
)

SPOTIFY_REDIRECT_URI = os.getenv(
    "SPOTIFY_REDIRECT_URI"
)


# Spotify'dan istediğimiz okuma izinleri
# Spotify read permissions we request
SPOTIFY_SCOPES = [
    "user-read-currently-playing",
    "user-read-playback-state",
    "user-read-recently-played",
    "user-library-read",
    "user-top-read",
    "playlist-modify-private",
    "user-follow-read",
    "playlist-read-private",
]


# OAuth isteğini korumak için rastgele state oluştur
# Create a random state value to protect the OAuth request
STATE = secrets.token_urlsafe(24)


def spotify_yetkilendirme_urlsi_olustur():
    # Spotify giriş bağlantısının parametrelerini oluştur
    # Build the parameters for the Spotify authorization URL
    params = {
        "client_id": SPOTIFY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": SPOTIFY_REDIRECT_URI,
        "scope": " ".join(
            SPOTIFY_SCOPES
        ),
        "state": STATE,
        "show_dialog": "true",
    }

    return (
        "https://accounts.spotify.com/authorize?"
        + urllib.parse.urlencode(
            params
        )
    )


def authorization_code_tokena_cevir(
    code: str
):
    # Client ID ve Client Secret bilgisini Basic Auth biçimine çevir
    # Convert Client ID and Client Secret to Basic Auth format
    bilgiler = (
        f"{SPOTIFY_CLIENT_ID}:"
        f"{SPOTIFY_CLIENT_SECRET}"
    )

    basic_auth = base64.b64encode(
        bilgiler.encode("utf-8")
    ).decode("utf-8")

    headers = {
        "Authorization": (
            f"Basic {basic_auth}"
        ),
        "Content-Type": (
            "application/x-www-form-urlencoded"
        ),
    }

    data = {
        "grant_type": (
            "authorization_code"
        ),
        "code": code,
        "redirect_uri": (
            SPOTIFY_REDIRECT_URI
        ),
    }

    # Spotify'dan access token ve refresh token al
    # Get access token and refresh token from Spotify
    with httpx.Client(
        timeout=20.0
    ) as client:

        response = client.post(
            "https://accounts.spotify.com/api/token",
            headers=headers,
            data=data,
        )

        response.raise_for_status()

        return response.json()


class SpotifyCallbackHandler(
    BaseHTTPRequestHandler
):
    def do_GET(self):
        # Spotify'ın callback adresine gönderdiği veriyi çöz
        # Parse the data Spotify sent to the callback URL
        parsed_url = urllib.parse.urlparse(
            self.path
        )

        params = urllib.parse.parse_qs(
            parsed_url.query
        )

        if "error" in params:
            self.send_response(400)
            self.end_headers()

            self.wfile.write(
                b"Spotify authorization failed."
            )

            return

        gelen_state = params.get(
            "state",
            [None]
        )[0]

        if gelen_state != STATE:
            self.send_response(400)
            self.end_headers()

            self.wfile.write(
                b"State verification failed."
            )

            return

        code = params.get(
            "code",
            [None]
        )[0]

        if not code:
            self.send_response(400)
            self.end_headers()

            self.wfile.write(
                b"Authorization code missing."
            )

            return

        try:
            token_data = (
                authorization_code_tokena_cevir(
                    code
                )
            )

            refresh_token = (
                token_data.get(
                    "refresh_token"
                )
            )

            if not refresh_token:
                raise RuntimeError(
                    "Refresh token gelmedi."
                )

            # Refresh token'ı doğrudan .env dosyasına kaydet
            # Save the refresh token directly into the .env file
            set_key(
                ".env",
                "SPOTIFY_REFRESH_TOKEN",
                refresh_token
            )

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "text/html; charset=utf-8"
            )

            self.end_headers()

            self.wfile.write(
                (
                    "<h2>Spotify Lain'e baglandi.</h2>"
                    "<p>Bu pencereyi kapatabilirsin.</p>"
                ).encode(
                    "utf-8"
                )
            )

            print(
                "\nSpotify bağlantısı başarılı."
            )

            print(
                "SPOTIFY_REFRESH_TOKEN "
                ".env dosyasına kaydedildi."
            )

        except Exception as hata:
            print(
                f"Spotify token hatası: {hata}"
            )

            self.send_response(500)
            self.end_headers()

            self.wfile.write(
                b"Token request failed."
            )

    # Terminalde gereksiz HTTP loglarını gösterme
    # Hide unnecessary HTTP logs in the terminal
    def log_message(
        self,
        format,
        *args
    ):
        return


def main():
    if (
        not SPOTIFY_CLIENT_ID
        or not SPOTIFY_CLIENT_SECRET
        or not SPOTIFY_REDIRECT_URI
    ):
        print(
            "Spotify .env değişkenlerinden "
            "biri eksik."
        )

        return

    auth_url = (
        spotify_yetkilendirme_urlsi_olustur()
    )

    print(
        "Spotify izin ekranı açılıyor..."
    )

    # Yetkilendirme sayfasını varsayılan tarayıcıda aç
    # Open the authorization page in the default browser
    webbrowser.open(
        auth_url
    )

    print(
        "Spotify'da izin verdikten sonra "
        "bu terminale geri dön."
    )

    # Spotify callback'ini yerelde bekle
    # Wait locally for Spotify's callback
    server = HTTPServer(
        (
            "127.0.0.1",
            8888
        ),
        SpotifyCallbackHandler
    )

    server.handle_request()

    server.server_close()


if __name__ == "__main__":
    main()