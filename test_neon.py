import os

from dotenv import load_dotenv
import psycopg


# .env dosyasındaki değişkenleri yükle
# Load variables from the .env file
load_dotenv()


# Neon bağlantı adresini al
# Get the Neon connection URL
database_url = os.getenv("DATABASE_URL")


# DATABASE_URL yoksa testi durdur
# Stop the test if DATABASE_URL is missing
if not database_url:
    raise ValueError(
        "DATABASE_URL .env dosyasında bulunamadı."
    )


# Neon Postgres veritabanına bağlan
# Connect to the Neon Postgres database
with psycopg.connect(
    database_url,
    connect_timeout=10
) as connection:

    with connection.cursor() as cursor:

        # Bağlantının gerçekten çalıştığını test et
        # Test that the connection really works
        cursor.execute(
            "SELECT current_database(), current_user;"
        )

        sonuc = cursor.fetchone()

        print(
            "Neon bağlantısı başarılı!"
        )

        print(
            f"Veritabanı: {sonuc[0]}"
        )

        print(
            f"Kullanıcı: {sonuc[1]}"
        )