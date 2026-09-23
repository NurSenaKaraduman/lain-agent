import os
import sqlite3

from pathlib import Path

from dotenv import load_dotenv
import psycopg


# Proje klasörünü bul
# Find the project directory
BASE_DIR = Path(__file__).resolve().parent


# .env dosyasını yükle
# Load the .env file
load_dotenv(
    BASE_DIR / ".env"
)


# Neon bağlantı adresini al
# Get the Neon connection URL
DATABASE_URL = os.getenv(
    "DATABASE_URL"
)


# Eski SQLite hafızasının konumu
# Location of the old SQLite memory
SQLITE_PATH = (
    BASE_DIR / "lain_memory.db"
)


if not DATABASE_URL:
    raise ValueError(
        "DATABASE_URL .env dosyasında bulunamadı."
    )


if not SQLITE_PATH.exists():
    raise FileNotFoundError(
        "lain_memory.db bulunamadı."
    )


# Eski SQLite mesajlarını oku
# Read old messages from SQLite
with sqlite3.connect(
    SQLITE_PATH
) as sqlite_connection:

    sqlite_cursor = (
        sqlite_connection.cursor()
    )

    sqlite_cursor.execute(
        """
        SELECT role, content, created_at
        FROM messages
        ORDER BY id ASC
        """
    )

    eski_mesajlar = (
        sqlite_cursor.fetchall()
    )


print(
    f"SQLite'ta {len(eski_mesajlar)} "
    "mesaj bulundu."
)


# Neon Postgres'e bağlan
# Connect to Neon Postgres
with psycopg.connect(
    DATABASE_URL,
    connect_timeout=10
) as postgres_connection:

    with postgres_connection.cursor() as cursor:

        # Neon'da messages tablosunu oluştur
        # Create the messages table in Neon
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id BIGSERIAL PRIMARY KEY,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (
                    role,
                    content,
                    created_at
                )
            )
            """
        )


        # Eski mesajları Neon'a aktar
        # Migrate old messages to Neon
        for role, content, created_at in eski_mesajlar:

            cursor.execute(
                """
                INSERT INTO messages (
                    role,
                    content,
                    created_at
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (
                    role,
                    content,
                    created_at
                )
                DO NOTHING
                """,
                (
                    role,
                    content,
                    created_at
                )
            )


print(
    "SQLite hafızası Neon'a aktarıldı."
)