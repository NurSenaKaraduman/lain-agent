import os
import asyncio
import io
import httpx
from pathlib import Path
from spotify_tools import (
    spotify_su_an_calan,
    spotify_top_verileri_getir,
)

from dotenv import load_dotenv

from google import genai
from google.genai import errors, types

from telegram import Update
from telegram.constants import ChatAction

from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)


from memory import (
    hafizayi_baslat,
    mesaj_kaydet,
    hafiza_metni_olustur,
    uzun_hafiza_metni_olustur,
    son_mesajlarda_ilgi_var_mi,
)



# Projenin ana klasörünü bul
# Find the project's main folder
BASE_DIR = Path(__file__).resolve().parent


# .env dosyasındaki gizli bilgileri yükle
# Load secret values from the .env file
load_dotenv(
    BASE_DIR / ".env"
)


# Gizli bilgileri ortam değişkenlerinden al
# Get secret values from environment variables
GEMINI_API_KEY = os.getenv(
    "GEMINI_API_KEY"
)

TELEGRAM_BOT_TOKEN = os.getenv(
    "TELEGRAM_BOT_TOKEN"
)

# Brave görsel arama anahtarı
# Brave image search API key
BRAVE_SEARCH_API_KEY = os.getenv("BRAVE_SEARCH_API_KEY")

ALLOWED_USER_ID = os.getenv(
    "ALLOWED_TELEGRAM_USER_ID"
)


# Eksik Gemini anahtarı varsa programı durdur
# Stop the program if the Gemini key is missing
if not GEMINI_API_KEY:

    raise ValueError(
        "GEMINI_API_KEY .env dosyasında bulunamadı."
    )


# Eksik Telegram tokenı varsa programı durdur
# Stop the program if the Telegram token is missing
if not TELEGRAM_BOT_TOKEN:

    raise ValueError(
        "TELEGRAM_BOT_TOKEN .env dosyasında bulunamadı."
    )


# Gemini istemcisini oluştur
# Create the Gemini client
gemini_client = genai.Client(
    api_key=GEMINI_API_KEY
)


# Lain'in karakter dosyasını oku
# Read Lain's personality file
PERSONA_PATH = BASE_DIR / "persona.txt"


with open(
    PERSONA_PATH,
    "r",
    encoding="utf-8"
) as dosya:

    SYSTEM_PROMPT = dosya.read()

# Lain'in hangi ortamda çalıştığını belirle
# Determine which environment Lain is running in
if os.getenv("RENDER") == "true":
    CALISMA_ORTAMI = "Render bulut sunucusu"
else:
    CALISMA_ORTAMI = "Sena'nın yerel bilgisayarı"

# Lain'in kalıcı SQLite hafızasını başlat
# Initialize Lain's persistent SQLite memory
hafizayi_baslat()


# Kullanacağımız Gemini modelleri
# Gemini models that we will use
MODELLER = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
]

# Sena'nın mesajının görsel araması gerektirip gerektirmediğine karar ver
# Decide whether Sena's message requires an image search
# Görsel isteğini konuşma bağlamıyla birlikte çözümle
# Resolve an image request together with conversation context
async def gorsel_istegini_cozumle(mesaj: str):

    # Son konuşmaları getir
    # Get recent conversation history
    gecmis = hafiza_metni_olustur(
        limit=15
    )

    karar_promptu = f"""
{SYSTEM_PROMPT}

Sen Lain'sin.

Aşağıda Sena ile yakın konuşma geçmişin var:

{gecmis}

Sena'nın şu anki mesajı:

{mesaj}

Elinde internette gerçek görseller arayabilen bir araç var.

Sena senden bir görsel, fotoğraf, profil resmi, meme,
görsel örnek veya internette bulabileceğin bir görüntü istiyorsa
bu aracı kullanabilirsin.

ÇOK ÖNEMLİ:

Yeni mesajı tek başına değerlendirme.
Önce yakın konuşma geçmişine bak.

Örneğin Sena:
"başka seç"
"daha doğal olsun"
"daha az yapay"
"erkek olan bir şey seç"
"öncekini sevmedim"

gibi bir devam mesajı yazarsa,
önceki görsel isteğinin devamı olduğunu anlamalısın.

Arama sorgusunu oluştururken:
- önceki konuşmadaki tercihleri koru,
- Sena'nın yeni düzeltmesini ekle,
- kendi kimliğin ve personanla çelişme,
- profil fotoğrafını kendin için seçiyorsan sana uygun bir sorgu üret.

Sadece görsel hakkında konuşmak ile gerçekten görsel istemek farklıdır.

Görsel gerekmiyorsa yalnızca:

NO_IMAGE

Görsel gerekiyorsa tam olarak:

USE_IMAGE
SEARCH: kısa ve iyi İngilizce Brave görsel arama sorgusu
CAPTION: Sena'ya fotoğrafla birlikte söylemek istediğin kısa doğal mesaj

Başka hiçbir şey yazma.
"""

    son_hata = None

    # İki tur dene
    # Try two rounds
    for tur in range(1, 3):

        for model in MODELLER:

            try:
                response = await gemini_client.aio.models.generate_content(
                    model=model,
                    contents=karar_promptu
                )

                if not response.text:
                    continue

                karar = response.text.strip()

                print(
                    f"Görsel arama kararı: {karar}"
                )

                if not karar.startswith("USE_IMAGE"):
                    return None

                sorgu = None
                caption = None

                for satir in karar.splitlines():

                    if satir.startswith("SEARCH:"):
                        sorgu = satir.replace(
                            "SEARCH:",
                            "",
                            1
                        ).strip()

                    elif satir.startswith("CAPTION:"):
                        caption = satir.replace(
                            "CAPTION:",
                            "",
                            1
                        ).strip()

                if not sorgu:
                    continue

                return {
                    "sorgu": sorgu,
                    "caption": caption or "Bunu seçtim."
                }

            except errors.ServerError as hata:
                son_hata = hata

                print(
                    f"{model} görsel kararında yoğun."
                )

                await asyncio.sleep(2)

            except Exception as hata:
                son_hata = hata

                print(
                    f"{model} görsel karar hatası: {hata}"
                )

                await asyncio.sleep(1)

        if tur == 1:
            await asyncio.sleep(3)

    print(
        f"Görsel kararı alınamadı: {son_hata}"
    )

    return None

# Brave sonuçları arasından görselleri gerçekten görerek seçim yap
# Choose among Brave results by actually viewing the images
async def lain_gorsel_sec(
    sonuclar: list[dict],
    kullanici_mesaji: str,
    arama_sorgusu: str
):

    gecmis = hafiza_metni_olustur(
        limit=15
    )

    adaylar = []

    # En fazla 5 görsel hazırla
    # Prepare at most 5 images
    for sonuc in sonuclar[:5]:

        gorsel_url = (
            sonuc.get("image_url")
            or sonuc.get("thumbnail_url")
        )

        if not gorsel_url:
            continue

        try:

            async with httpx.AsyncClient(
                timeout=20.0,
                follow_redirects=True
            ) as client:

                response = await client.get(
                    gorsel_url,
                    headers={
                        "User-Agent": "Mozilla/5.0"
                    }
                )

                response.raise_for_status()

            mime_type = (
                response.headers
                .get("content-type", "image/jpeg")
                .split(";")[0]
            )

            if not mime_type.startswith("image/"):
                continue

            adaylar.append(
                {
                    "sonuc": sonuc,
                    "bytes": response.content,
                    "mime_type": mime_type
                }
            )

        except Exception as hata:

            print(
                f"Aday görsel indirilemedi: {hata}"
            )

    if not adaylar:
        return None


    secim_promptu = f"""
{SYSTEM_PROMPT}

Sen Lain'sin.

Yakın konuşma geçmişin:

{gecmis}

Sena'nın son mesajı:

{kullanici_mesaji}

Brave için oluşturduğun arama sorgusu:

{arama_sorgusu}

Şimdi sana arama sonuçlarından birkaç GERÇEK GÖRSEL gösterilecek.

Bunların arasından kendin seçim yap.

Özellikle Sena'nın yakın konuşmada söylediği düzeltmeleri dikkate al.

Eğer kendine profil fotoğrafı seçiyorsan:
- kendi personana uygun olsun,
- önceki konuşmadaki kimlik özelliklerinle çelişmesin,
- bariz stok görsel hissi verenleri mümkünse ele,
- üzerinde büyük watermark/yazı bulunanları mümkünse ele,
- yapay veya aşırı üretilmiş görünenleri Sena bunu istemiyorsa ele,
- görüntünün içeriğine gerçekten bakarak karar ver.

Tam olarak şu formatta cevap ver:

CHOICE: 1
CAPTION: Bu görseli neden seçtiğini Sena'ya doğal biçimde söyle.

Sadece gösterilen aday numaralarından birini seç.
"""

    contents = [
        secim_promptu
    ]

    # Her görseli numarasıyla modele göster
    # Show each image to the model with its number
    for index, aday in enumerate(
        adaylar,
        start=1
    ):

        contents.append(
            f"ADAY {index}"
        )

        contents.append(
            types.Part.from_bytes(
                data=aday["bytes"],
                mime_type=aday["mime_type"]
            )
        )


    son_hata = None

    for tur in range(1, 3):

        for model in MODELLER:

            try:

                print(
                    f"Görsel seçimi için model deneniyor: {model}"
                )

                response = await gemini_client.aio.models.generate_content(
                    model=model,
                    contents=contents
                )

                if not response.text:
                    continue

                secim_metni = response.text.strip()

                print(
                    f"Lain görsel seçimi: {secim_metni}"
                )

                secilen_numara = None
                caption = None

                for satir in secim_metni.splitlines():

                    if satir.startswith("CHOICE:"):

                        numara_metni = satir.replace(
                            "CHOICE:",
                            "",
                            1
                        ).strip()

                        try:
                            secilen_numara = int(
                                numara_metni
                            )
                        except ValueError:
                            pass

                    elif satir.startswith("CAPTION:"):

                        caption = satir.replace(
                            "CAPTION:",
                            "",
                            1
                        ).strip()


                if (
                    secilen_numara is None
                    or secilen_numara < 1
                    or secilen_numara > len(adaylar)
                ):
                    continue


                secilen = adaylar[
                    secilen_numara - 1
                ]

                return {
                    "bytes": secilen["bytes"],
                    "mime_type": secilen["mime_type"],
                    "sonuc": secilen["sonuc"],
                    "caption": caption or "Bunu seçtim."
                }


            except errors.ServerError as hata:

                son_hata = hata

                print(
                    f"{model} görsel seçiminde yoğun."
                )

                await asyncio.sleep(2)


            except Exception as hata:

                son_hata = hata

                print(
                    f"{model} görsel seçim hatası: {hata}"
                )

                await asyncio.sleep(1)


        if tur == 1:
            await asyncio.sleep(3)


    print(
        f"Lain adaylar arasından seçim yapamadı: {son_hata}"
    )

    return None


# Brave sonuçlarındaki görselleri görerek seçim yap
# Choose by actually viewing the Brave image results
async def lain_gorsel_sec(
    sonuclar: list[dict],
    kullanici_mesaji: str,
    arama_sorgusu: str
):
    gecmis = hafiza_metni_olustur(
        limit=15
    )

    adaylar = []

    # Görselleri tek HTTP istemcisiyle indir
    # Download images using a single HTTP client
    async with httpx.AsyncClient(
        timeout=20.0,
        follow_redirects=True
    ) as client:

        for sonuc in sonuclar[:5]:

            gorsel_url = (
                sonuc.get("image_url")
                or sonuc.get("thumbnail_url")
            )

            if not gorsel_url:
                continue

            try:
                response = await client.get(
                    gorsel_url,
                    headers={
                        "User-Agent": "Mozilla/5.0"
                    }
                )

                response.raise_for_status()

                mime_type = (
                    response.headers
                    .get("content-type", "image/jpeg")
                    .split(";")[0]
                )

                if not mime_type.startswith("image/"):
                    continue

                adaylar.append(
                    {
                        "bytes": response.content,
                        "mime_type": mime_type,
                        "sonuc": sonuc
                    }
                )

            except Exception as hata:
                print(
                    f"Aday görsel indirilemedi: {hata}"
                )

    if not adaylar:
        return None

    secim_promptu = f"""
{SYSTEM_PROMPT}

Sen Lain'sin.

Sena ile yakın konuşma geçmişin:

{gecmis}

Sena'nın şu anki mesajı:

{kullanici_mesaji}

İnternette yaptığın görsel aramasının sorgusu:

{arama_sorgusu}

Şimdi sana Brave aramasından gelen gerçek görseller gösterilecek.

Bu görsellerin İÇERİĞİNİ gerçekten incele ve
Sena'nın isteğine en uygun olanı seç.

Yakın konuşmadaki düzeltmeleri de unutma.

Örneğin Sena:
- daha doğal olsun
- daha az yapay olsun
- başka bir tane seç
- erkek olsun
- önceki hoşuma gitmedi

gibi şeyler söylediyse bunları yeni seçiminde uygula.

Kendine profil fotoğrafı seçiyorsan kendi personana uygun davran.

Mümkünse:
- büyük watermark bulunan görselleri ele,
- üzerinde büyük yazılar bulunanları ele,
- bariz stok reklam görüntülerini ele,
- Sena istemiyorsa aşırı yapay görünenleri ele,
- kişinin/nesnenin istenen özelliklerle uyumlu olup olmadığına bak.

Sadece şu formatta cevap ver:

CHOICE: 1
CAPTION: Sena'ya seçimin hakkında söylemek istediğin kısa doğal cümle

CHOICE değeri yalnızca gösterilen aday numaralarından biri olmalı.
"""

    contents = [
        secim_promptu
    ]

    # Adayların tamamını Gemini'ye gerçekten göster
    # Actually show all candidates to Gemini
    for index, aday in enumerate(
        adaylar,
        start=1
    ):
        baslik = (
            aday["sonuc"].get("title")
            or ""
        )

        contents.append(
            f"ADAY {index}\nBaşlık: {baslik}"
        )

        contents.append(
            types.Part.from_bytes(
                data=aday["bytes"],
                mime_type=aday["mime_type"]
            )
        )

    son_hata = None

    # Modelleri iki tur dene
    # Try the models for two rounds
    for tur in range(1, 3):

        for model in MODELLER:

            try:
                print(
                    f"Görsel seçimi için model deneniyor: {model}"
                )

                response = await gemini_client.aio.models.generate_content(
                    model=model,
                    contents=contents
                )

                if not response.text:
                    continue

                secim_metni = response.text.strip()

                print(
                    f"Lain görsel seçimi: {secim_metni}"
                )

                secilen_numara = None
                caption = None

                for satir in secim_metni.splitlines():

                    if satir.startswith("CHOICE:"):
                        deger = satir.replace(
                            "CHOICE:",
                            "",
                            1
                        ).strip()

                        try:
                            secilen_numara = int(
                                deger
                            )
                        except ValueError:
                            secilen_numara = None

                    elif satir.startswith("CAPTION:"):
                        caption = satir.replace(
                            "CAPTION:",
                            "",
                            1
                        ).strip()

                if (
                    secilen_numara is not None
                    and 1 <= secilen_numara <= len(adaylar)
                ):
                    secilen = adaylar[
                        secilen_numara - 1
                    ]

                    return {
                        "bytes": secilen["bytes"],
                        "mime_type": secilen["mime_type"],
                        "sonuc": secilen["sonuc"],
                        "caption": caption
                    }

            except errors.ServerError as hata:
                son_hata = hata

                print(
                    f"{model} görsel seçiminde yoğun."
                )

                await asyncio.sleep(2)

            except Exception as hata:
                son_hata = hata

                print(
                    f"{model} görsel seçim hatası: {hata}"
                )

                await asyncio.sleep(1)

        if tur == 1:
            await asyncio.sleep(3)

    # Gemini seçim yapamazsa sistem tamamen çökmesin
    # Do not let the whole system fail if Gemini cannot choose
    print(
        f"Görsel seçimi yapılamadı, ilk aday kullanılacak. "
        f"Son hata: {son_hata}"
    )

    return {
        "bytes": adaylar[0]["bytes"],
        "mime_type": adaylar[0]["mime_type"],
        "sonuc": adaylar[0]["sonuc"],
        "caption": None
    }
# Gemini'den güvenli şekilde cevap almaya çalış
# Try to get a response from Gemini safely
async def geminiden_cevap_al(mesaj):

    son_hata: Exception | None = None


    # Son 15 mesajı kalıcı hafızadan getir
    # Get the last 15 messages from persistent memory
    gecmis = hafiza_metni_olustur(
        limit=15
    )


    # Önce yakın hafızada ilgili bilgi var mı kontrol et
    # First check whether relevant information exists in recent memory
    yakin_hafizada_var = son_mesajlarda_ilgi_var_mi(
        mesaj,
        limit=15
    )

    # Hafıza kontrol sonucunu terminalde göster
    # Show the memory check result in the terminal
    print(
        f"Hafıza kontrol sonucu: {yakin_hafizada_var}"
    )

    # Yakın hafızada ilgili bilgi varsa tüm geçmişi tarama
    # Do not search the entire history if recent memory is sufficient
    if yakin_hafizada_var:

        ilgili_anilar = (
            "İlgili bilgi yakın konuşma geçmişinde bulundu. "
            "Uzun dönem hafıza taranmadı."
        )

        print(
            "Hafıza: Son 15 mesaj yeterli."
        )


    else:

        print(
            "Hafıza: Son 15 mesajda ilgili bilgi bulunamadı. "
            "Uzun dönem hafıza taranıyor..."
        )

        ilgili_anilar = uzun_hafiza_metni_olustur(
            mesaj,
            limit=8
        )


    # Bütün model listesini en fazla 2 tur dene
    # Try the entire model list for up to 2 rounds
    for tur in range(1, 3):

        print(
            f"\n--- Gemini deneme turu {tur}/2 ---"
        )


        # Her modeli sırayla dene
        # Try each model one by one
        for model in MODELLER:

            try:

                print(
                    f"Gemini deneniyor: {model}"
                )


                response = await gemini_client.aio.models.generate_content(
                    model=model,
                    contents=f"""
{SYSTEM_PROMPT}

Çalışma ortamın:
{CALISMA_ORTAMI}

Bu çalışma ortamı bilgisi gerçektir.
Sena çalışma ortamını sorduğunda bu bilgiyi kullan.
Çalışma ortamını tahmin etme veya uydurma.

Aşağıda Sena ile yaptığın yakın konuşmaların bir kısmı bulunuyor.

Yakın konuşma geçmişi:
{gecmis}

Gerekirse uzun dönem hafızadan bulunan ilgili kayıtlar:
{ilgili_anilar}

Önemli:
Eski kayıtları yalnızca gerçekten ilgiliyse kullan.
Bir kayıt alakasız görünüyorsa cevaba zorla dahil etme.
Bir bilgiyi hatırlamıyorsan uydurma.

Sena'nın yeni mesajı:
{mesaj}
"""
                )


                if response.text:

                    print(
                        f"Cevap veren model: {model}"
                    )

                    return response.text


            # 503 gibi geçici Google sunucu hatalarını yakala
            # Catch temporary Google server errors such as 503
            except errors.ServerError as hata:

                son_hata = hata

                print(
                    f"{model} yoğun veya geçici olarak "
                    "kullanılamıyor."
                )

                await asyncio.sleep(2)


            # Diğer beklenmeyen hataları yakala
            # Catch other unexpected errors
            except Exception as hata:

                son_hata = hata

                print(
                    f"{model} hatası: {hata}"
                )

                await asyncio.sleep(1)


        # İlk tur başarısızsa kısa süre bekle
        # Wait briefly if the first round fails
        if tur == 1:

            print(
                "Bütün modeller meşgul. "
                "5 saniye bekleyip yeniden deneniyor..."
            )

            await asyncio.sleep(5)


    # İki turdan sonra hâlâ cevap yoksa hata ver
    # Raise an error if there is still no response after two rounds
    raise RuntimeError(
        "Gemini modellerine iki deneme turundan sonra "
        "hâlâ ulaşılamıyor. "
        f"Son hata: {son_hata}"
    )

# Google Search kullanarak güncel internet araştırması yap
# Search the live web using Google Search
async def internetten_ara(sorgu):

    son_hata: Exception | None = None

    # Google Search aracını hazırla
    # Prepare the Google Search tool
    search_tool = types.Tool(
        google_search=types.GoogleSearch()
    )

    search_config = types.GenerateContentConfig(
        tools=[search_tool]
    )

    # Çalışan ilk Gemini modelini kullan
    # Use the first available Gemini model
    for model in MODELLER:

        try:

            print(
                f"Web araması için model deneniyor: {model}"
            )

            response = await gemini_client.aio.models.generate_content(
                model=model,
                contents=f"""
{SYSTEM_PROMPT}

Şimdi canlı internet araştırması yap.

Sena'nın araştırmak istediği konu:
{sorgu}

Kurallar:
- Güncel bilgiler için Google Search kullan.
- Kaynaksız kesin iddialar uydurma.
- Birbiriyle çelişen kaynaklar varsa bunu belirt.
- Cevabı Türkçe ve anlaşılır yaz.
- Gereksiz uzun yazma.
""",
                config=search_config
            )

            if response.text:

                print(
                    f"Web aramasına cevap veren model: {model}"
                )

                return response


        except errors.ServerError as hata:

            son_hata = hata

            print(
                f"{model} web aramasında yoğun. "
                "Diğer modele geçiliyor..."
            )

            await asyncio.sleep(2)


        except Exception as hata:

            son_hata = hata

            print(
                f"{model} web arama hatası: {hata}"
            )

            await asyncio.sleep(1)


    raise RuntimeError(
        "İnternet araştırması şu anda yapılamadı. "
        f"Son hata: {son_hata}"
    )

# Google Search cevabındaki kaynakları çıkar
# Extract sources from a Google Search grounded response
def kaynaklari_cikar(response):

    kaynaklar = []

    try:

        metadata = (
            response
            .candidates[0]
            .grounding_metadata
        )

        chunks = metadata.grounding_chunks or []

        for chunk in chunks:

            if chunk.web:

                baslik = chunk.web.title or "Kaynak"
                link = chunk.web.uri

                kaynak = f"- {baslik}\n{link}"

                if kaynak not in kaynaklar:
                    kaynaklar.append(kaynak)

    except Exception:

        pass

    return kaynaklar

# Uzun mesajları Telegram'ın sınırına göre böl
# Split long messages according to Telegram's limit
async def uzun_mesaj_gonder(
    update,
    metin
):

    parca_boyutu = 4000


    for i in range(
        0,
        len(metin),
        parca_boyutu
    ):

        await update.message.reply_text(
            metin[
                i:i + parca_boyutu
            ]
        )

# Lain cevap hazırlarken "yazıyor..." göstergesini canlı tut
# Keep the "typing..." indicator active while Lain prepares a response
async def yaziyor_goster(bot, chat_id):

    try:

        while True:

            await bot.send_chat_action(
                chat_id=chat_id,
                action=ChatAction.TYPING
            )

            # Telegram göstergesini kaybetmeden yenile
            # Refresh before Telegram removes the indicator
            await asyncio.sleep(4)

    except asyncio.CancelledError:

        # Lain cevap verdiğinde döngüyü sessizce bitir
        # Quietly stop the loop when Lain has replied
        pass

# /start komutu
# /start command
async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    await update.message.reply_text(
        "Merhaba Sena. Ben Lain.\n"
        "Gemini bağlantım ve hafızam aktif."
    )


# /id komutu
# /id command
async def show_id(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = (
        update.effective_user.id
    )


    await update.message.reply_text(
        f"Telegram User ID'n:\n{user_id}"
    )

# /ara komutu ile internet araştırması yap
# Search the internet with the /ara command
async def ara(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    if (
        ALLOWED_USER_ID
        and str(user_id) != ALLOWED_USER_ID
    ):

        await update.message.reply_text(
            "Bu bot özel kullanıma ayrılmış."
        )

        return


    # /ara komutundan sonraki kelimeleri al
    # Get the words after the /ara command
    sorgu = " ".join(
        context.args
    )


    if not sorgu:

        await update.message.reply_text(
            "Ne araştırmamı istediğini yaz tatlım.\n\n"
            "Örnek:\n"
            "/ara bugün yapay zekada ne oldu?"
        )

        return


    typing_task = asyncio.create_task(
        yaziyor_goster(
            context.bot,
            update.effective_chat.id
        )
    )


    try:

        response = await internetten_ara(
            sorgu
        )

        cevap = response.text

        kaynaklar = kaynaklari_cikar(
            response
        )


        if kaynaklar:

            cevap += (
                "\n\nKaynaklar:\n"
                + "\n\n".join(kaynaklar[:5])
            )


        await uzun_mesaj_gonder(
            update,
            cevap
        )


    except Exception as hata:

        print(
            f"Web arama hatası: {hata}"
        )

        await update.message.reply_text(
            "İnternet araştırmasında geçici bir sorun çıktı."
        )


    finally:

        typing_task.cancel()

        try:
            await typing_task

        except asyncio.CancelledError:
            pass

# Telegram'dan gelen görseli analiz et
# Analyze an image received from Telegram
async def gorsel_cevapla(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    # Yalnızca Sena kullanabilsin
    # Allow only Sena to use the bot
    if (
        ALLOWED_USER_ID
        and str(user_id) != ALLOWED_USER_ID
    ):
        return


    typing_task = asyncio.create_task(
        yaziyor_goster(
            context.bot,
            update.effective_chat.id
        )
    )


    try:

        # Telegram en yüksek çözünürlüklü fotoğrafı sona koyar
        # Telegram puts the highest-resolution photo last
        fotograf = update.message.photo[-1]

        telegram_file = await fotograf.get_file()


        # Görseli RAM'e indir
        # Download the image into memory
        buffer = io.BytesIO()

        await telegram_file.download_to_memory(
            out=buffer
        )

        image_bytes = buffer.getvalue()


        # Fotoğrafla birlikte yazı gönderildiyse onu da kullan
        # Use the caption too if one was sent with the photo
        kullanici_notu = (
            update.message.caption
            or "Bu görseli incele ve bana gördüklerini anlat."
        )


        son_hata = None


        for model in MODELLER:

            try:

                print(
                    f"Görsel için model deneniyor: {model}"
                )


                response = await gemini_client.aio.models.generate_content(
                    model=model,
                    contents=[
                        f"""
{SYSTEM_PROMPT}

Çalışma ortamın:
{CALISMA_ORTAMI}

Sena sana bir görsel gönderdi.

Sena'nın görselle birlikte söylediği:
{kullanici_notu}

Görselde gerçekten gördüğün şeylere dayan.
Göremediğin ayrıntıları uydurma.
Sena soru sormuşsa doğrudan sorusuna cevap ver.
""",
                        types.Part.from_bytes(
                            data=image_bytes,
                            mime_type="image/jpeg"
                        )
                    ]
                )


                if response.text:

                    mesaj_kaydet(
                        "user",
                        f"[Görsel] {kullanici_notu}"
                    )

                    mesaj_kaydet(
                        "assistant",
                        response.text
                    )

                    await uzun_mesaj_gonder(
                        update,
                        response.text
                    )

                    return


            except errors.ServerError as hata:

                son_hata = hata

                print(
                    f"{model} görsel analizinde yoğun."
                )

                await asyncio.sleep(2)


            except Exception as hata:

                son_hata = hata

                print(
                    f"{model} görsel hatası: {hata}"
                )


        raise RuntimeError(
            f"Görsel analiz edilemedi. Son hata: {son_hata}"
        )


    except Exception as hata:

        print(
            f"Görsel işleme hatası: {hata}"
        )

        await update.message.reply_text(
            "Görseli şu anda okuyamadım tatlım. "
            "Biraz sonra tekrar deneyelim."
        )


    finally:

        typing_task.cancel()

        try:
            await typing_task

        except asyncio.CancelledError:
            pass


# Telegram'dan gelen ses kaydını dinle ve cevap ver
# Listen to a Telegram voice message and respond
async def ses_cevapla(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    # Yalnızca izin verilen kullanıcı kullanabilsin
    # Allow only the authorized user to use this feature
    if (
        ALLOWED_USER_ID
        and str(user_id) != ALLOWED_USER_ID
    ):
        return


    typing_task = asyncio.create_task(
        yaziyor_goster(
            context.bot,
            update.effective_chat.id
        )
    )


    try:

        ses = update.message.voice

        telegram_file = await ses.get_file()


        # Ses dosyasını RAM'e indir
        # Download the audio file into memory
        buffer = io.BytesIO()

        await telegram_file.download_to_memory(
            out=buffer
        )

        audio_bytes = buffer.getvalue()


        mime_type = (
            ses.mime_type
            or "audio/ogg"
        )


        son_hata = None


        for model in MODELLER:

            try:

                print(
                    f"Ses için model deneniyor: {model}"
                )


                response = await gemini_client.aio.models.generate_content(
                    model=model,
                    contents=[
                        f"""
{SYSTEM_PROMPT}

Çalışma ortamın:
{CALISMA_ORTAMI}

Sena sana bir ses kaydı gönderdi.

Ses kaydını dikkatlice dinle.
Sena'nın ne söylediğini anlamaya çalış.
Sanki sana aynı şeyi yazılı mesaj olarak göndermiş gibi doğal biçimde cevap ver.

Gerekmedikçe konuşmanın transkriptini tekrar etme.
Doğrudan Sena'nın söylediğine cevap ver.

Ses tonu hakkında yorum yapacaksan yalnızca gerçekten duyabildiğin
özelliklere dayan.
Sena'nın ruh hali hakkında kesin varsayım yapma.
""",
                        types.Part.from_bytes(
                            data=audio_bytes,
                            mime_type=mime_type
                        )
                    ]
                )


                if response.text:

                    mesaj_kaydet(
                        "user",
                        "[Sena bir ses kaydı gönderdi]"
                    )

                    mesaj_kaydet(
                        "assistant",
                        response.text
                    )


                    await uzun_mesaj_gonder(
                        update,
                        response.text
                    )

                    return


            except errors.ServerError as hata:

                son_hata = hata

                print(
                    f"{model} ses analizinde yoğun."
                )

                await asyncio.sleep(2)


            except Exception as hata:

                son_hata = hata

                print(
                    f"{model} ses hatası: {hata}"
                )

                await asyncio.sleep(1)


        raise RuntimeError(
            f"Ses kaydı işlenemedi. Son hata: {son_hata}"
        )


    except Exception as hata:

        print(
            f"Ses işleme hatası: {hata}"
        )

        await update.message.reply_text(
            "Ses kaydını şu anda dinleyemedim tatlım. "
            "Biraz sonra tekrar deneyebiliriz."
        )


    finally:

        typing_task.cancel()

        try:
            await typing_task

        except asyncio.CancelledError:
            pass


# Telegram'dan gelen videoyu Gemini ile analiz et
# Analyze a Telegram video with Gemini
async def video_cevapla(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user_id = update.effective_user.id

    # Bot sadece izin verilen kullanıcı için çalışsın
    # Allow the bot to work only for the authorized user
    if ALLOWED_USER_ID and str(user_id) != ALLOWED_USER_ID:
        await update.message.reply_text(
            "Bu bot özel kullanıma ayrılmış."
        )
        return

    video = update.message.video

    if not video:
        return

    # Telegram Bot API indirme sınırını aşan videoları engelle
    # Block videos exceeding Telegram Bot API download limit
    maksimum_boyut = 20 * 1024 * 1024

    if (
        video.file_size is not None
        and video.file_size > maksimum_boyut
    ):
        await update.message.reply_text(
            "Bu video benim Telegram üzerinden indirebileceğim "
            "boyuttan büyük. Şimdilik 20 MB altındaki videoları "
            "gönderebilirsin."
        )
        return

    typing_task = asyncio.create_task(
        yaziyor_goster(
            context.bot,
            update.effective_chat.id
        )
    )

    try:
        # Telegram'daki video dosyasını al
        # Get the video file from Telegram
        telegram_dosyasi = await context.bot.get_file(
            video.file_id
        )

        # Videoyu belleğe indir
        # Download the video into memory
        video_verisi = await telegram_dosyasi.download_as_bytearray()

        mime_type = (
            video.mime_type
            or "video/mp4"
        )

        # Videoyla birlikte yazılan açıklamayı al
        # Get the caption sent together with the video
        kullanici_mesaji = (
            update.message.caption
            or "Bu videoyu incele ve doğal şekilde yorumla."
        )

        # Yakın konuşma geçmişini al
        # Get recent conversation history
        gecmis = hafiza_metni_olustur(
            limit=15
        )

        video_promptu = f"""
{SYSTEM_PROMPT}

Sena ile yakın konuşma geçmişin:

{gecmis}

Sena sana bir video gönderdi.

Videoyla birlikte söylediği şey:

{kullanici_mesaji}

Videonun görüntülerini ve içeriğini gerçekten incele.

Videoda gördüğün şeyleri uydurma.
Emin olmadığın bir ayrıntıyı kesinmiş gibi söyleme.

Sena videoyla ilgili bir soru sorduysa doğrudan onu cevapla.
Sadece video gönderdiyse videoya Lain olarak doğal şekilde tepki ver.

Cevabın Sena ile normal konuşmandaki karakterinle uyumlu olsun.
"""

        contents = [
            video_promptu,

            # Gerçek video verisini Gemini'ye gönder
            # Send the actual video data to Gemini
            types.Part.from_bytes(
                data=bytes(video_verisi),
                mime_type=mime_type
            )
        ]

        son_hata = None
        cevap = None

        # Gemini modellerini iki tur dene
        # Try Gemini models for two rounds
        for tur in range(1, 3):

            print(
                f"\n--- Video Gemini deneme turu {tur}/2 ---"
            )

            for model in MODELLER:

                try:
                    print(
                        f"Video için Gemini deneniyor: {model}"
                    )

                    response = (
                        await gemini_client.aio.models.generate_content(
                            model=model,
                            contents=contents
                        )
                    )

                    if response.text:
                        cevap = response.text.strip()

                        print(
                            f"Videoyu cevaplayan model: {model}"
                        )

                        break

                except errors.ServerError as hata:
                    son_hata = hata

                    print(
                        f"{model} video analizinde yoğun."
                    )

                    await asyncio.sleep(2)

                except Exception as hata:
                    son_hata = hata

                    print(
                        f"{model} video analiz hatası: {hata}"
                    )

                    await asyncio.sleep(1)

            if cevap:
                break

            if tur == 1:
                await asyncio.sleep(3)

        if not cevap:
            raise RuntimeError(
                "Video Gemini tarafından analiz edilemedi. "
                f"Son hata: {son_hata}"
            )

        # Video mesajını hafızaya kaydet
        # Save the video message to memory
        mesaj_kaydet(
            "user",
            f"[Video] {kullanici_mesaji}"
        )

        mesaj_kaydet(
            "assistant",
            cevap
        )

        # Lain'in cevabını Telegram'a gönder
        # Send Lain's response to Telegram
        await uzun_mesaj_gonder(
            update,
            cevap
        )

    except Exception as hata:
        print(
            f"Video işleme hatası: {hata}"
        )

        await update.message.reply_text(
            "Videoyu işlerken bir sorun çıktı. "
            "Biraz sonra tekrar deneyebilirsin."
        )

    finally:
        typing_task.cancel()

        try:
            await typing_task
        except asyncio.CancelledError:
            pass

# Brave üzerinden internette görsel ara
# Search the web for images using Brave
async def brave_gorsel_ara(
    sorgu: str,
    adet: int = 8
) -> list[dict]:

    if not BRAVE_SEARCH_API_KEY:
        raise RuntimeError(
            "BRAVE_SEARCH_API_KEY bulunamadı."
        )

    url = (
        "https://api.search.brave.com/"
        "res/v1/images/search"
    )

    headers = {
        "Accept": "application/json",
        "X-Subscription-Token": BRAVE_SEARCH_API_KEY
    }

    params = {
        "q": sorgu,
        "count": min(adet, 20),
        "safesearch": "strict",
        "country": "ALL"
    }

    async with httpx.AsyncClient(
        timeout=20.0,
        follow_redirects=True
    ) as client:

        response = await client.get(
            url,
            headers=headers,
            params=params
        )

        response.raise_for_status()

        data = response.json()

    sonuclar = []

    for sonuc in data.get("results", []):

        properties = (
            sonuc.get("properties")
            or {}
        )

        thumbnail = (
            sonuc.get("thumbnail")
            or {}
        )

        image_url = (
            properties.get("url")
            or thumbnail.get("src")
        )

        if not image_url:
            continue

        sonuclar.append(
            {
                "title": sonuc.get("title") or "",
                "image_url": image_url,
                "thumbnail_url": thumbnail.get("src"),
                "source_page": sonuc.get("url"),
                "source": sonuc.get("source") or ""
            }
        )

    return sonuclar


# Brave görsel aramasını Telegram üzerinden test et
# Test Brave image search through Telegram
async def testimage(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not context.args:
        await update.message.reply_text(
            "Kullanım: /testimage humanoid robot"
        )
        return

    sorgu = " ".join(context.args)

    try:
        sonuclar = await brave_gorsel_ara(
            sorgu,
            adet=5
        )

        if not sonuclar:
            await update.message.reply_text(
                "Bu arama için görsel bulamadım."
            )
            return

        sonuc = sonuclar[0]

        gorsel_url = (
            sonuc.get("image_url")
            or sonuc.get("thumbnail_url")
        )

        # Görseli önce indiriyoruz
        # Download the image first
        async with httpx.AsyncClient(
            timeout=20.0,
            follow_redirects=True
        ) as client:

            response = await client.get(
                gorsel_url,
                headers={
                    "User-Agent": "Mozilla/5.0"
                }
            )

            response.raise_for_status()

        buffer = io.BytesIO(
            response.content
        )

        buffer.name = "brave_image.jpg"

        await update.message.reply_photo(
            photo=buffer,
            caption=(
                f"🔎 {sorgu}\n\n"
                f"{sonuc.get('title', '')}"
            )
        )

    except Exception as hata:
        print(
            f"Brave test görsel hatası: {hata}"
        )

        await update.message.reply_text(
            f"Görsel arama testi başarısız oldu:\n{hata}"
        )

# Normal Telegram mesajlarını işle
# Handle normal Telegram messages

async def cevapla(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id


    # Botu yalnızca izin verilen kullanıcı kullanabilsin
    # Allow only the authorized user to use the bot
    if (
        ALLOWED_USER_ID
        and str(user_id) != ALLOWED_USER_ID
    ):

        await update.message.reply_text(
            "Bu bot özel kullanıma ayrılmış."
        )

        return


    # Sena'nın gönderdiği mesajı al
    # Get the message sent by Sena
    kullanici_mesaji = update.message.text


    # Lain cevap verene kadar "yazıyor..." göstergesini çalıştır
    # Keep the "typing..." indicator active until Lain replies
    typing_task = asyncio.create_task(
        yaziyor_goster(
            context.bot,
            update.effective_chat.id
        )
    )


    try:

        # Önce Lain bu mesaj için görsel aramak istiyor mu kontrol et
        # First check whether Lain wants to search for an image
        gorsel_istegi = await gorsel_istegini_cozumle(
            kullanici_mesaji
        )


        if gorsel_istegi:

            print(
                f"Lain görsel arıyor: "
                f"{gorsel_istegi['sorgu']}"
            )

            # Brave üzerinden aday görselleri bul
            # Find candidate images through Brave
            sonuclar = await brave_gorsel_ara(
                gorsel_istegi["sorgu"],
                adet=5
            )


            if sonuclar:

                # Lain adayları gerçekten görerek seçim yapsın
                # Let Lain actually view and choose among candidates
                secim = await lain_gorsel_sec(
                    sonuclar,
                    kullanici_mesaji,
                    gorsel_istegi["sorgu"]
                )

                if secim:

                    buffer = io.BytesIO(
                        secim["bytes"]
                    )

                    buffer.name = "lain_selected_image.jpg"

                    cevap = (
                        secim.get("caption")
                        or gorsel_istegi["caption"]
                    )

                    # Sena'nın mesajını hafızaya kaydet
                    # Save Sena's message to memory
                    mesaj_kaydet(
                        "user",
                        kullanici_mesaji
                    )

                    # Lain'in görsel seçimini hafızaya kaydet
                    # Save Lain's image choice to memory
                    mesaj_kaydet(
                        "assistant",
                        (
                            f"{cevap} "
                            f"[Görsel araması: "
                            f"{gorsel_istegi['sorgu']}]"
                        )
                    )

                    # Seçilen görseli Telegram'a gönder
                    # Send the selected image to Telegram
                    await update.message.reply_photo(
                        photo=buffer,
                        caption=cevap
                    )

                    return


        # Görsel gerekmiyorsa normal Lain konuşmasına devam et
        # Continue with normal Lain conversation if no image is needed
        cevap = await geminiden_cevap_al(
            kullanici_mesaji
        )


        # Sena'nın mesajını kalıcı hafızaya kaydet
        # Save Sena's message to persistent memory
        mesaj_kaydet(
            "user",
            kullanici_mesaji
        )


        # Lain'in cevabını kalıcı hafızaya kaydet
        # Save Lain's response to persistent memory
        mesaj_kaydet(
            "assistant",
            cevap
        )


        # Cevabı Telegram'a gönder
        # Send the response to Telegram
        await uzun_mesaj_gonder(
            update,
            cevap
        )


    except Exception as hata:

        # Terminalde gerçek hatayı göster
        # Show the real error in the terminal
        print(
            f"Lain hata yakaladı: {hata}"
        )


        await update.message.reply_text(
            "Gemini tarafında geçici bir "
            "bağlantı sorunu var. "
            "Biraz sonra tekrar deneyebilirsin."
        )


    finally:

        # Cevap hazır olduğunda "yazıyor..." döngüsünü durdur
        # Stop the "typing..." loop when the response is ready
        typing_task.cancel()

        try:
            await typing_task

        except asyncio.CancelledError:
            pass

    
# Spotify'da şu anda çalan parçayı göster
# Show the currently playing Spotify track
async def spotify_now(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user_id = update.effective_user.id

    if ALLOWED_USER_ID and str(user_id) != ALLOWED_USER_ID:
        await update.message.reply_text(
            "Bu bot özel kullanıma ayrılmış."
        )
        return

    try:
        bilgi = await spotify_su_an_calan()

        if not bilgi:
            await update.message.reply_text(
                "Şu anda Spotify'da çalan bir şey göremiyorum."
            )
            return

        # Spotify verisini Lain'e yorumlat
        # Let Lain comment on the Spotify data
        yorum = await geminiden_cevap_al(
            f"""
        Bu mesaj Sena'dan gelmiş bir normal mesaj değil.
        Bu, Spotify aracından aldığın gerçek veridir.

        Sena şu anda şunu dinliyor:

        Şarkı: {bilgi['sarki']}
        Sanatçı: {bilgi['sanatci']}
        Albüm: {bilgi['album']}

        Sena'ya Lain olarak doğal ve kısa bir yorum yap.
        1-3 cümle yeterli.
        Veride olmayan bir şeyi kesinmiş gibi uydurma.
        Şarkı ve sanatçı isimlerini değiştirme.
        """
        )

        cevap = (
            f"🎧 {bilgi['sarki']} — "
            f"{bilgi['sanatci']}\n\n"
            f"{yorum}"
        )

        await update.message.reply_text(
            cevap
        )

    except Exception as hata:
        print(
            f"Spotify hatası: {hata}"
        )

        await update.message.reply_text(
            "Spotify'a ulaşırken bir sorun çıktı."
        )

# Sena'nın Spotify müzik zevkini analiz et
# Analyze Sena's Spotify listening taste
async def spotify_analiz(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user_id = update.effective_user.id

    if ALLOWED_USER_ID and str(user_id) != ALLOWED_USER_ID:
        await update.message.reply_text(
            "Bu bot özel kullanıma ayrılmış."
        )
        return

    try:
        await update.message.reply_text(
            "Spotify geçmişine bakıyorum..."
        )

        veri = await spotify_top_verileri_getir(
            limit=10
        )

        satirlar = []

        etiketler = {
            "son_4_hafta": "SON 4 HAFTA",
            "son_6_ay": "SON 6 AY",
            "uzun_donem": "UZUN DÖNEM",
        }

        for anahtar, etiket in etiketler.items():

            bolum = veri.get(
                anahtar,
                {}
            )

            satirlar.append(
                f"\n--- {etiket} ---"
            )

            satirlar.append(
                "En çok dinlenen sanatçılar:"
            )

            for index, sanatci in enumerate(
                bolum.get(
                    "sanatcilar",
                    []
                ),
                start=1
            ):
                satirlar.append(
                    f"{index}. {sanatci}"
                )

            satirlar.append(
                "\nEn çok dinlenen şarkılar:"
            )

            for index, sarki in enumerate(
                bolum.get(
                    "sarkilar",
                    []
                ),
                start=1
            ):
                satirlar.append(
                    f"{index}. "
                    f"{sarki['sarki']} — "
                    f"{sarki['sanatci']}"
                )

        spotify_metni = "\n".join(
            satirlar
        )

        analiz = await geminiden_cevap_al(
            f"""
Bu, Spotify aracından aldığın gerçek Sena verisidir:

{spotify_metni}

Bu veriyi Lain olarak analiz et.

Özellikle:
- son 4 hafta ile 6 ayı karşılaştır,
- uzun dönem alışkanlıklarını fark et,
- tekrar eden sanatçı ve şarkılara dikkat et,
- yeni yükselen veya gerileyen ilgileri belirt,
- yalnızca verinin desteklediği örüntülerden söz et.

Sadece listeyi tekrar etme.
Sena'nın müzik zevkine dair doğal ve ilginç bir analiz yap.
"""
        )

        await uzun_mesaj_gonder(
            update,
            analiz
        )

    except Exception as hata:
        print(
            f"Spotify analiz hatası: {hata}"
        )

        await update.message.reply_text(
            "Spotify analizini yaparken "
            "bir sorun çıktı."
        )

# Opt-in autonomous controls and bounded research
from autonomy import set_mode, get_status
from agent_research import research_and_review

def otonom_yetkili(update):
    return bool(
        ALLOWED_USER_ID and update.effective_user and update.effective_chat
        and str(update.effective_user.id) == ALLOWED_USER_ID
        and update.effective_chat.type == "private"
    )

async def otonom_komut(update, context):
    if not otonom_yetkili(update):
        return
    command = update.message.text.split()[0].split("@")[0].lower()
    try:
        if command == "/otonomac":
            await asyncio.to_thread(set_mode, "checkin")
            await update.message.reply_text("Günlük check-in açık (18:00-23:00). /otonomkapat ile durdur.")
        elif command == "/otonomkonu":
            topic = " ".join(context.args)
            if not topic or len(topic) > 500:
                await update.message.reply_text("Kullanım: /otonomkonu <kamusal araştırma konusu>")
                return
            await asyncio.to_thread(set_mode, "research", topic)
            await update.message.reply_text("Günlük kamusal araştırma açık. /otonomkapat ile durdur.")
        elif command == "/otonomkapat":
            await asyncio.to_thread(set_mode, "off")
            await update.message.reply_text("Otonom mesajlar kapalı.")
        else:
            mode, topic, last = await asyncio.to_thread(get_status)
            await update.message.reply_text(
                f"Mod: {mode}\nKonu: {topic or '-'}\nSon çalışma: {last or '-'}\n"
                "Otomatik çalışma ayrıca zamanlayıcı gerektirir."
            )
    except Exception as exc:
        print(f"Autonomy command failed: {type(exc).__name__}")
        await update.message.reply_text("Otonom ayar değiştirilemedi.")

async def arastir_komut(update, context):
    if not otonom_yetkili(update):
        return
    query = " ".join(context.args).strip()
    if not query or len(query) > 500:
        await update.message.reply_text("Kullanım: /arastir <kamusal araştırma konusu>")
        return
    await update.message.reply_text("Researcher araştırıyor; Reviewer taslağı kontrol edecek.")
    try:
        result = await research_and_review(query, gemini_client, MODELLER)
        await uzun_mesaj_gonder(update, result.format())
    except Exception as exc:
        print(f"Research command failed: {type(exc).__name__}")
        await update.message.reply_text("Kaynaklı araştırma tamamlanamadı.")

# Telegram uygulamasını oluştur
# Create the Telegram application
app = (
    ApplicationBuilder()
    .token(
        TELEGRAM_BOT_TOKEN
    )
    .build()
)


# /start komutunu bota ekle
# Add the /start command to the bot
app.add_handler(
    CommandHandler(
        "start",
        start
    )
)


# /id komutunu bota ekle
# Add the /id command to the bot
app.add_handler(
    CommandHandler(
        "id",
        show_id
    )
)

app.add_handler(
    CommandHandler(
        "ara",
        ara
    )
)

app.add_handler(
    CommandHandler(
        "spotify",
        spotify_now
    )
)

# Fotoğrafları Lain'e yönlendir
# Route photos to Lain
app.add_handler(
    MessageHandler(
        filters.PHOTO,
        gorsel_cevapla
    )
)


# Ses kayıtlarını Lain'e yönlendir
# Route voice messages to Lain
app.add_handler(
    MessageHandler(
        filters.VOICE,
        ses_cevapla
    )
)

# Videoları Lain'e yönlendir
# Route videos to Lain
app.add_handler(
    MessageHandler(
        filters.VIDEO,
        video_cevapla
    )
)

app.add_handler(
    CommandHandler(
        "spotianaliz",
        spotify_analiz
    )
)

# Brave görsel arama test komutu
# Brave image search test command
app.add_handler(
    CommandHandler(
        "testimage",
        testimage
    )
)

app.add_handler(CommandHandler("arastir", arastir_komut))
app.add_handler(CommandHandler(
    ["otonomac", "otonomkonu", "otonomkapat", "otonomdurum"], otonom_komut
))

# Normal yazılı mesajları Lain'e yönlendir
# Route normal text messages to Lain
app.add_handler(
    MessageHandler(
        filters.TEXT
        & ~filters.COMMAND,
        cevapla
    )
)


print(
    "Lain Telegram'da aktif..."
)

print(
    "LAIN SURUM: HAFIZA-KONTROL-V2"
)

print(
    "SQLite hafızası aktif. "
    "Yakın bağlam limiti: 15 mesaj."
)


# Telegram mesajlarını sürekli dinle
# Continuously listen for Telegram messages
# Render'ın verdiği portu al
# Get the port provided by Render
PORT = int(
    os.getenv(
        "PORT",
        "10000"
    )
)


# Render'ın otomatik oluşturduğu public adres
# Public URL automatically provided by Render
RENDER_EXTERNAL_URL = os.getenv(
    "RENDER_EXTERNAL_URL"
)


# Telegram webhook güvenlik anahtarı
# Telegram webhook security secret
WEBHOOK_SECRET = os.getenv(
    "WEBHOOK_SECRET"
)


# Render üzerinde çalışıyorsak webhook kullan
# Use webhook when running on Render
if os.getenv("RENDER") == "true":

    if not RENDER_EXTERNAL_URL:
        raise ValueError(
            "RENDER_EXTERNAL_URL bulunamadı."
        )

    if not WEBHOOK_SECRET:
        raise ValueError(
            "WEBHOOK_SECRET bulunamadı."
        )


    print(
        "Lain bulutta webhook modunda aktif..."
    )


    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path="telegram",
        webhook_url=(
            f"{RENDER_EXTERNAL_URL}/telegram"
        ),
        secret_token=WEBHOOK_SECRET,
        drop_pending_updates=False,
    )


# Kendi bilgisayarımızda çalışıyorsak polling kullan
# Use polling when running on the local computer
else:

    print(
        "Lain yerelde polling modunda aktif..."
    )

    app.run_polling()