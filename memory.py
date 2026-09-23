import os
import re

from datetime import datetime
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


if not DATABASE_URL:
    raise ValueError(
        "DATABASE_URL .env dosyasında bulunamadı."
    )


# Neon bağlantısı oluştur
# Create a Neon connection
def baglanti_ac():

    return psycopg.connect(
        DATABASE_URL,
        connect_timeout=10
    )


# Hafıza tablosunu oluştur
# Create the memory table
def hafizayi_baslat():

    with baglanti_ac() as connection:

        with connection.cursor() as cursor:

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


# Yeni mesajı hafızaya kaydet
# Save a new message to memory
def mesaj_kaydet(
    role,
    content
):

    with baglanti_ac() as connection:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO messages (
                    role,
                    content,
                    created_at
                )
                VALUES (%s, %s, %s)
                """,
                (
                    role,
                    content,
                    datetime.now().isoformat()
                )
            )


# Son mesajları getir
# Get recent messages
def son_mesajlari_getir(
    limit=15
):

    with baglanti_ac() as connection:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT id, role, content
                FROM messages
                ORDER BY id DESC
                LIMIT %s
                """,
                (limit,)
            )

            rows = cursor.fetchall()


    # Kronolojik sıraya çevir
    # Convert back to chronological order
    rows.reverse()

    return rows


# Metinden anahtar kelimeler çıkar
# Extract keywords from text
def anahtar_kelimeleri_bul(
    metin
):

    kelimeler = re.findall(
        r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+",
        metin.lower()
    )


    gereksiz = {
        "bir",
        "bu",
        "şu",
        "ile",
        "ve",
        "ya",
        "da",
        "de",
        "mi",
        "mı",
        "mu",
        "mü",
        "ne",
        "ben",
        "sen",
        "biz",
        "için",
        "gibi",
        "çok",
        "daha",
    }


    sonuc = []


    for kelime in kelimeler:

        if (
            len(kelime) >= 3
            and kelime not in gereksiz
        ):

            sonuc.append(
                kelime
            )


    return list(
        dict.fromkeys(sonuc)
    )


# Tüm geçmişten ilgili mesajları bul
# Find relevant messages from the entire history
def ilgili_mesajlari_getir(
    sorgu,
    limit=8
):

    anahtarlar = (
        anahtar_kelimeleri_bul(
            sorgu
        )
    )


    if not anahtarlar:
        return []


    with baglanti_ac() as connection:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT id, role, content
                FROM messages
                ORDER BY id DESC
                """
            )

            mesajlar = (
                cursor.fetchall()
            )


    puanli_mesajlar = []


    for (
        message_id,
        role,
        content
    ) in mesajlar:

        kucuk_metin = (
            content.lower()
        )

        puan = 0


        for kelime in anahtarlar:

            if kelime in kucuk_metin:
                puan += 1


        if puan > 0:

            puanli_mesajlar.append(
                (
                    puan,
                    message_id,
                    role,
                    content
                )
            )


    puanli_mesajlar.sort(
        key=lambda x: (
            x[0],
            x[1]
        ),
        reverse=True
    )


    return (
        puanli_mesajlar[:limit]
    )


# Son konuşmaları Gemini için metne çevir
# Convert recent conversations into text for Gemini
def hafiza_metni_olustur(
    limit=15
):

    mesajlar = (
        son_mesajlari_getir(
            limit=limit
        )
    )


    if not mesajlar:

        return (
            "Henüz yakın konuşma kaydı yok."
        )


    sonuc = []


    for _, role, content in mesajlar:

        if role == "user":
            isim = "Sena"

        else:
            isim = "Lain"


        sonuc.append(
            f"{isim}: {content}"
        )


    return "\n".join(
        sonuc
    )


# Uzun dönem hafızadan ilgili kayıtları getir
# Get relevant records from long-term memory
def uzun_hafiza_metni_olustur(
    sorgu,
    limit=8
):

    mesajlar = (
        ilgili_mesajlari_getir(
            sorgu,
            limit=limit
        )
    )


    if not mesajlar:

        return (
            "Bu konuyla ilgili eski "
            "bir kayıt bulunamadı."
        )


    sonuc = []


    for (
        _,
        _,
        role,
        content
    ) in mesajlar:

        if role == "user":
            isim = "Sena"

        else:
            isim = "Lain"


        sonuc.append(
            f"{isim}: {content}"
        )


    return "\n".join(
        sonuc
    )


# Son 15 mesajda ilgili bilgi var mı kontrol et
# Check whether recent memory contains relevant information
def son_mesajlarda_ilgi_var_mi(
    sorgu,
    limit=15
):

    anahtarlar = (
        anahtar_kelimeleri_bul(
            sorgu
        )
    )


    if not anahtarlar:
        return False


    mesajlar = (
        son_mesajlari_getir(
            limit=limit
        )
    )


    for _, _, content in mesajlar:

        kucuk_metin = (
            content.lower()
        )


        for kelime in anahtarlar:

            if kelime in kucuk_metin:
                return True


    return False