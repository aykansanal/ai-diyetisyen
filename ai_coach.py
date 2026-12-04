"""AI Diyetisyen - yapay zekâ koçu (Gemini API, google-genai SDK).
Geliştiren: Aykan Sanal (Görsel Programlama I, Aralık 2026)

İki görevi var:
  1) menu_olustur()   : Python'ın hesapladığı kesin öğün hedeflerini prompt'a gömer,
                        Gemini'den Türk mutfağına uygun, gramajlı günlük menüyü
                        JSON (yapılandırılmış çıktı) olarak ister.
  2) sohbet_cevapla() : Kullanıcının sorularını, günün kalan makro bakiyesini bilerek cevaplar.

Güvenli yedek (fallback): API anahtarı yoksa, paket yüklenemezse ya da istek hata verirse
uygulama çökmez. Menü yerine optimizer.py'nin matematiksel menüsü, o da olmazsa sabit
bir demo menü döner; sohbet de kurallı (çevrimdışı) bir cevapla devam eder.
"""

import hashlib
import json
import os
import re
import time

from pydantic import BaseModel, Field

from calculator import Makrolar
import optimizer

MODEL = "gemini-3.8-flash"
# Model kaldırılmışsa (404) ya da o an yoğunsa (503, zaman aşımı) sıradaki adlar denenir;
# hiçbiri çalışmazsa anahtarın erişebildiği modeller listelenip en yeni Flash modeli seçilir.
YEDEK_MODELLER = ["gemini-3.7-flash", "gemini-3.6-flash", "gemini-flash-latest", "gemini-2.5-flash"]

# Tek isteğin en uzun bekleme süresi (ms) ve bir cevap için toplam süre (sn).
# Kütüphane varsayılan olarak süre sınırı koymaz; sunucu yoğunken arayüz sonsuza kadar bekler.
ISTEK_ZAMAN_ASIMI_MS = 45_000
TOPLAM_SURE_SN = 100

# Anahtar başına bulunan çalışan model (her istekte yeniden denememek için).
_CALISAN_MODEL: dict[str, str] = {}

SISTEM_TALIMATI = (
    "Sen Türkçe konuşan, kanıta dayalı çalışan bir diyetisyen asistanısın. "
    "Türk mutfağını iyi bilirsin; pratik, ev ortamında yapılabilir ve gramajı belli öneriler verirsin. "
    "Kullanıcının alerji ve sevmediği yiyecekleri asla önermezsin. "
    "Tıbbi teşhis koymazsın; hastalık, gebelik, ilaç kullanımı gibi durumlarda doktora/diyetisyene yönlendirirsin. "
    "Cevapların kısa, net ve uygulanabilir olur."
)


# ---------- Yapılandırılmış çıktı şeması (Gemini bu şemaya uygun JSON döndürür) ----------

class MenuBesini(BaseModel):
    ad: str = Field(description="Besinin adı, örn. 'Haşlanmış yumurta'")
    miktar: str = Field(description="Ev ölçüsü ve gram, örn. '2 adet (100 g)'")
    kalori: int


class Ogun(BaseModel):
    ogun: str = Field(description="Kahvaltı, Öğle, Akşam veya Ara Öğün")
    baslik: str = Field(description="Öğüne kısa, iştah açıcı bir başlık")
    besinler: list[MenuBesini]
    kalori: int
    protein_g: int
    karb_g: int
    yag_g: int
    hazirlama: str = Field(description="1-2 cümlelik pratik hazırlama notu")


class GunlukMenu(BaseModel):
    ogunler: list[Ogun]
    gunun_ipucu: str = Field(description="Kullanıcıya bugüne özel tek cümlelik beslenme ipucu")


# ---------- Yardımcılar ----------

def api_anahtari_bul(arayuzden: str | None) -> str | None:
    """Öncelik: arayüze girilen anahtar, sonra GEMINI_API_KEY / GOOGLE_API_KEY ortam değişkeni."""
    anahtar = (arayuzden or "").strip()
    return anahtar or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def _istemci(api_key: str):
    # İçe aktarma burada: paket kurulu değilse bile uygulamanın geri kalanı çalışsın.
    from google import genai
    from google.genai import types
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=ISTEK_ZAMAN_ASIMI_MS))


def _model_ayari(ad: str, config):
    """Gemini 3 modellerinde düşünme düzeyini düşürür: menü ve sohbet için derin akıl
    yürütme gerekmez, cevap birkaç kat hızlanır. Eski modeller bu ayarı tanımadığı
    için onlarda yapılandırma olduğu gibi kalır."""
    if not ad.startswith("gemini-3") or config is None:
        return config
    from google.genai import types
    return config.model_copy(update={"thinking_config": types.ThinkingConfig(thinking_level="LOW")})


def _icerik_uret(api_key: str, contents, config, model: str = MODEL):
    """Gemini'ye tek bir istek gönderir.

    İstemci 'with' bloğunda tutulur. Önemli: genai.Client nesnesi bir değişkende
    tutulmazsa Python onu hemen siler, silinirken de bağlantıyı kapatır; istek
    "client has been closed" hatasıyla hiç gönderilmeden düşer.
    """
    anahtar_izi = hashlib.sha256(api_key.encode()).hexdigest()
    son_hata = None
    denenen: set[str] = set()
    bitis = time.monotonic() + TOPLAM_SURE_SN
    with _istemci(api_key) as istemci:
        sira = [_CALISAN_MODEL.get(anahtar_izi), model] + YEDEK_MODELLER
        listelendi = False
        while True:
            for ad in sira:
                if not ad or ad in denenen:
                    continue
                if son_hata is not None and time.monotonic() > bitis:
                    raise son_hata        # toplam süre doldu: arayüzü daha fazla bekletme
                denenen.add(ad)
                try:
                    yanit = istemci.models.generate_content(
                        model=ad, contents=contents, config=_model_ayari(ad, config))
                    _CALISAN_MODEL[anahtar_izi] = ad
                    return yanit
                except Exception as e:
                    if _gecilebilir_mi(e):
                        son_hata = e      # model yok, yoğun ya da zaman aşımı: sıradakini dene
                        continue
                    raise                 # anahtar, kota vb. hatalar doğrudan bildirilir
            if listelendi:
                break
            # Sabit adların hiçbiri çalışmadı: anahtarın erişebildiği modellerden seç.
            listelendi = True
            sira = _flash_modelleri(istemci)
    raise son_hata


def _gecilebilir_mi(hata: Exception) -> bool:
    """Başka bir modelle denemeye değer hata mı? (model yok, sunucu yoğun, zaman aşımı)"""
    metin = f"{type(hata).__name__}: {hata}"
    isaretler = ("NOT_FOUND", "404", "is not found", "503", "UNAVAILABLE", "500", "INTERNAL",
                 "504", "DEADLINE_EXCEEDED", "Timeout", "timed out", "429", "RESOURCE_EXHAUSTED")
    return any(i in metin for i in isaretler)


def _flash_modelleri(istemci) -> list[str]:
    """Anahtarın metin üretebildiği Flash modellerini en yeniden eskiye sıralar.

    Kararlı sürümler önizleme (preview/exp) sürümlerinden önce gelir; görsel, ses,
    canlı ve 'lite' gibi özel modeller elenir.
    """
    try:
        modeller = list(istemci.models.list())
    except Exception:
        return []
    adaylar = []
    for m in modeller:
        ad = (m.name or "").removeprefix("models/")
        eylemler = m.supported_actions or []
        if "flash" not in ad or "generateContent" not in eylemler:
            continue
        if any(k in ad for k in ("lite", "image", "tts", "live", "audio", "embedding", "8b")):
            continue
        surum = re.search(r"gemini-(\d+(?:\.\d+)?)", ad)
        if not surum:
            continue
        kararli = not any(k in ad for k in ("preview", "exp"))
        adaylar.append((kararli, float(surum.group(1)), ad))
    adaylar.sort(reverse=True)
    return [ad for _, _, ad in adaylar]


def kullanilan_model(api_key: str | None) -> str:
    """Bu anahtarla en son yanıt veren model (henüz istek yoksa varsayılan model)."""
    if not api_key:
        return MODEL
    return _CALISAN_MODEL.get(hashlib.sha256(api_key.encode()).hexdigest(), MODEL)


def _hata_metni(hata: Exception) -> str:
    """Hata mesajını kısa, anlaşılır ve anahtarı içermeyecek şekilde gösterir."""
    metin = f"{type(hata).__name__}: {hata}"
    if "API_KEY_INVALID" in metin or "API key not valid" in metin:
        return "API anahtarı geçersiz; Google AI Studio'dan kopyaladığın anahtarı kontrol et"
    if "429" in metin or "RESOURCE_EXHAUSTED" in metin:
        return "Gemini kotası doldu; bir dakika sonra tekrar dene"
    if "PERMISSION_DENIED" in metin or "403" in metin:
        return "Bu anahtarın Gemini API izni yok (403)"
    if "503" in metin or "UNAVAILABLE" in metin:
        return "Gemini modelleri şu an çok yoğun (503); birkaç dakika sonra tekrar dene"
    if "Timeout" in metin or "timed out" in metin or "DEADLINE_EXCEEDED" in metin:
        return "Gemini zamanında cevap vermedi (zaman aşımı); biraz sonra tekrar dene"
    return metin[:300]


def _makro_satiri(m: Makrolar) -> str:
    m = m.yuvarla()
    return f"{m.kalori} kcal, {m.protein_g} g protein, {m.karb_g} g karbonhidrat, {m.yag_g} g yağ"


# ---------- 1) Menü ----------

def menu_prompt(ogun_hedefleri: dict[str, Makrolar], kisitlamalar: list[str],
                sevilmeyenler: list[str], referans_plan: dict | None) -> str:
    """Python'ın hesapladığı sayıları kısıt olarak içeren prompt."""
    satirlar = ["Aşağıdaki KESİN hedeflere uyan, Türk mutfağına uygun bir günlük menü hazırla.", "",
                "Öğün hedefleri (Python ile Mifflin-St Jeor + TDEE + makro dağılımından hesaplandı):"]
    for ogun, hedef in ogun_hedefleri.items():
        satirlar.append(f"- {ogun}: {_makro_satiri(hedef)}")
    satirlar += [
        "",
        f"Diyet kısıtları / alerjiler: {', '.join(kisitlamalar) if kisitlamalar else 'yok'}",
        f"Kesinlikle kullanma (sevmediği yiyecekler): {', '.join(sevilmeyenler) if sevilmeyenler else 'yok'}",
        "",
        "Kurallar:",
        "- Her öğünün kalori ve makroları hedefe ±%10 içinde olsun; değerleri gerçekçi besin tablolarına göre hesapla.",
        "- Her besinin miktarını ev ölçüsü + gram olarak yaz (örn. '1 su bardağı (200 g)').",
        "- Öğünler sırasıyla: Kahvaltı, Öğle, Akşam, Ara Öğün.",
        "- Pratik, mevsimine uygun ve ulaşılabilir malzemeler seç.",
    ]
    if referans_plan:
        satirlar += ["", "Matematiksel optimizasyonun (doğrusal programlama) bulduğu referans kombinasyon. "
                         "Bunu temel alabilir, lezzet ve çeşitlilik için benzer değerli besinlerle değiştirebilirsin:"]
        for ogun, tablo in referans_plan.items():
            if tablo is not None and not tablo.empty:
                liste = ", ".join(f"{r['Besin']} {r['Gram']} g" for _, r in tablo.iterrows())
                satirlar.append(f"- {ogun}: {liste}")
    return "\n".join(satirlar)


def gemini_menu(api_key: str, prompt: str, model: str = MODEL) -> dict:
    """Gemini'den JSON menü ister ve sözlük olarak döndürür (hata olursa istisna fırlatır)."""
    from google.genai import types

    yanit = _icerik_uret(
        api_key,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SISTEM_TALIMATI,
            response_mime_type="application/json",
            response_json_schema=GunlukMenu.model_json_schema(),
            # Sıcaklık (temperature) verilmez: Gemini 3 modellerinde varsayılan 1.0 önerilir,
            # düşük değerler tekrara düşmeye yol açabiliyor.
        ),
        model=model,
    )
    return menu_json_coz(yanit)


def menu_json_coz(yanit) -> dict:
    """SDK'nın ayrıştırdığı veriyi (parsed) ya da ham metni Pydantic şemasıyla doğrular."""
    ayrisan = getattr(yanit, "parsed", None)
    if isinstance(ayrisan, GunlukMenu):
        menu = ayrisan
    elif isinstance(ayrisan, dict):
        menu = GunlukMenu.model_validate(ayrisan)
    else:
        menu = GunlukMenu.model_validate(json.loads(yanit.text))
    if not menu.ogunler:
        raise ValueError("Model boş menü döndürdü.")
    return menu.model_dump()


def optimizasyon_menusu(plan: dict) -> dict:
    """optimizer.py'nin tablolarını, yapay zekâ menüsüyle aynı biçime çevirir."""
    basliklar = {"Kahvaltı": "Dengeli Türk kahvaltısı", "Öğle": "Doyurucu öğle tabağı",
                 "Akşam": "Hafif akşam sofrası", "Ara Öğün": "Enerji veren ara öğün"}
    ogunler = []
    for ogun, tablo in plan.items():
        if tablo is None or tablo.empty:
            continue
        toplam = optimizer.tablo_toplami(tablo).yuvarla()
        ogunler.append({
            "ogun": ogun,
            "baslik": basliklar.get(ogun, ogun),
            "besinler": [{"ad": r["Besin"], "miktar": f"{r['Gram']} g", "kalori": int(r["Kalori"])}
                         for _, r in tablo.iterrows()],
            "kalori": toplam.kalori, "protein_g": toplam.protein_g,
            "karb_g": toplam.karb_g, "yag_g": toplam.yag_g,
            "hazirlama": "Gramajlar hedef makrolarına en yakın kombinasyon olarak hesaplandı; "
                         "mutfak tartısıyla ölçmen en doğrusu.",
        })
    return {"ogunler": ogunler,
            "gunun_ipucu": "Gün içine yayarak en az 2-2,5 litre su içmeyi unutma."}


def demo_menu() -> dict:
    """Son çare: hiçbir hesap yapılamazsa gösterilen sabit örnek menü (yaklaşık 2000 kcal)."""
    return {
        "ogunler": [
            {"ogun": "Kahvaltı", "baslik": "Klasik kahvaltı",
             "besinler": [{"ad": "Haşlanmış yumurta", "miktar": "2 adet (100 g)", "kalori": 155},
                          {"ad": "Beyaz peynir", "miktar": "1 kibrit kutusu (30 g)", "kalori": 80},
                          {"ad": "Tam buğday ekmeği", "miktar": "2 ince dilim (60 g)", "kalori": 150},
                          {"ad": "Domates, salatalık", "miktar": "1 tabak (150 g)", "kalori": 25},
                          {"ad": "Zeytin", "miktar": "5 adet (20 g)", "kalori": 50}],
             "kalori": 460, "protein_g": 30, "karb_g": 34, "yag_g": 23,
             "hazirlama": "Yumurtaları 8-9 dakika haşla; sebzeleri doğrayıp yanına koy."},
            {"ogun": "Öğle", "baslik": "Izgara tavuk ve bulgur",
             "besinler": [{"ad": "Izgara tavuk göğsü", "miktar": "1 porsiyon (150 g)", "kalori": 250},
                          {"ad": "Bulgur pilavı", "miktar": "5 yemek kaşığı (150 g)", "kalori": 210},
                          {"ad": "Çoban salatası", "miktar": "1 kase (150 g)", "kalori": 70},
                          {"ad": "Ayran", "miktar": "1 su bardağı (200 ml)", "kalori": 75}],
             "kalori": 605, "protein_g": 56, "karb_g": 50, "yag_g": 18,
             "hazirlama": "Tavuğu kekik ve az zeytinyağıyla marine edip ızgarada pişir."},
            {"ogun": "Akşam", "baslik": "Ev usulü sebze ve mercimek",
             "besinler": [{"ad": "Mercimek çorbası", "miktar": "1 kase (250 g)", "kalori": 150},
                          {"ad": "Zeytinyağlı taze fasulye", "miktar": "1 porsiyon (250 g)", "kalori": 190},
                          {"ad": "Yoğurt", "miktar": "1 kase (150 g)", "kalori": 90},
                          {"ad": "Tam buğday ekmeği", "miktar": "1 dilim (40 g)", "kalori": 100}],
             "kalori": 530, "protein_g": 24, "karb_g": 63, "yag_g": 19,
             "hazirlama": "Çorbayı önceden pişirip porsiyonlara bölebilirsin."},
            {"ogun": "Ara Öğün", "baslik": "Meyve ve kuruyemiş",
             "besinler": [{"ad": "Elma", "miktar": "1 orta boy (150 g)", "kalori": 80},
                          {"ad": "Badem", "miktar": "10 adet (15 g)", "kalori": 87}],
             "kalori": 167, "protein_g": 4, "karb_g": 24, "yag_g": 8,
             "hazirlama": "Öğle ile akşam arasında tüket."},
        ],
        "gunun_ipucu": "Bu sabit bir örnek menüdür; kendi hedeflerin için profilini doldur.",
    }


def menu_olustur(api_key: str | None, ogun_hedefleri: dict[str, Makrolar], kisitlamalar: list[str],
                 sevilmeyenler: list[str], yapay_zeka: bool = True,
                 plan: dict | None = None) -> tuple[dict, str, str | None, dict]:
    """Menüyü üretir. Dönüş: (menü, kaynak, hata mesajı, optimizasyon planı).
    kaynak: "gemini" | "optimizasyon" | "demo"
    plan: önceden hesaplanmış optimizasyon sonucu verilirse yeniden hesaplanmaz.
    """
    hata = None
    if plan is None:
        try:
            plan = optimizer.gunluk_plan(ogun_hedefleri, kisitlamalar, sevilmeyenler)
        except Exception as e:  # SciPy yoksa ya da çözücü hata verirse
            plan = {}
            hata = f"Optimizasyon yapılamadı ({_hata_metni(e)})"

    anahtar = api_anahtari_bul(api_key)
    if yapay_zeka and anahtar:
        try:
            prompt = menu_prompt(ogun_hedefleri, kisitlamalar, sevilmeyenler, plan or None)
            return gemini_menu(anahtar, prompt), "gemini", hata, plan
        except Exception as e:
            hata = f"Gemini isteği başarısız, yedek menü gösteriliyor ({_hata_metni(e)})"

    if plan and any(not t.empty for t in plan.values()):
        return optimizasyon_menusu(plan), "optimizasyon", hata, plan
    return demo_menu(), "demo", hata, plan


# ---------- 2) Sohbet asistanı ----------

def sohbet_baglami(profil_metni: str, hedef: Makrolar, yenen: Makrolar, kalan: Makrolar,
                   menu: dict | None) -> str:
    """Asistanın her soruda bildiği güncel durum (sistem talimatına eklenir)."""
    satirlar = [
        "KULLANICI PROFİLİ: " + profil_metni,
        "GÜNLÜK HEDEF: " + _makro_satiri(hedef),
        "BUGÜN YEDİKLERİ (işaretlediği öğünler): " + _makro_satiri(yenen),
        "KALAN BAKİYE: " + _makro_satiri(kalan),
    ]
    if menu:
        for o in menu.get("ogunler", []):
            besinler = ", ".join(f"{b['ad']} {b['miktar']}" for b in o.get("besinler", []))
            satirlar.append(f"PLANDAKİ {o['ogun'].upper()}: {besinler} ({o['kalori']} kcal)")
    satirlar.append("Soruları bu sayılara göre, gerekirse gram vererek cevapla.")
    return "\n".join(satirlar)


def gemini_sohbet(api_key: str, gecmis: list[dict], baglam: str, model: str = MODEL) -> str:
    """Sohbet geçmişini (rol + içerik) Gemini'ye gönderir, cevabı metin olarak döndürür."""
    from google.genai import types

    icerikler = [
        types.Content(role="user" if m["rol"] == "user" else "model",
                      parts=[types.Part(text=m["icerik"])])
        for m in gecmis
    ]
    yanit = _icerik_uret(
        api_key,
        model=model,
        contents=icerikler,
        config=types.GenerateContentConfig(
            system_instruction=SISTEM_TALIMATI + "\n\n" + baglam,
        ),
    )
    return (yanit.text or "").strip() or "Şu an cevap üretemedim, soruyu biraz farklı sorar mısın?"


def cevrimdisi_cevap(soru: str, kalan: Makrolar, kisitlamalar: list[str], sevilmeyenler: list[str],
                     anahtar_var: bool = False) -> str:
    """API olmadan kurallı cevap: kalan bakiyeyi söyler ve kalan makrolara en yakın
    akşam kombinasyonunu optimizasyonla hesaplayıp önerir."""
    k = kalan.yuvarla()
    parcalar = [f"**Kalan bakiyen:** {k.kalori} kcal · {k.protein_g} g protein · "
                f"{k.karb_g} g karbonhidrat · {k.yag_g} g yağ."]
    if k.kalori <= 100:
        parcalar.append("Bugünkü hedefine ulaşmışsın. Acıkırsan salatalık, domates gibi "
                        "çok düşük kalorili sebzeler ya da şekersiz çay/su tercih et.")
    else:
        try:
            adaylar = optimizer.uygun_besinler(optimizer.besinleri_yukle(), kisitlamalar, sevilmeyenler)
            hedef = Makrolar(max(k.kalori, 1), max(k.protein_g, 1), max(k.karb_g, 1), max(k.yag_g, 1))
            tablo = optimizer.ogun_optimize_et(adaylar, hedef, "Akşam")
            if tablo is not None and not tablo.empty:
                liste = ", ".join(f"{r['Besin']} ({r['Gram']} g)" for _, r in tablo.iterrows())
                parcalar.append(f"Kalan makrolarına en yakın kombinasyon (doğrusal programlama ile): {liste}.")
        except Exception:
            pass
        soru_k = soru.casefold()
        if "dışarı" in soru_k or "restoran" in soru_k:
            parcalar.append("Dışarıda yiyeceksen gün içindeki diğer öğünleri protein ağırlıklı ve "
                            "hafif tut (ızgara tavuk, salata, yoğurt); dışarıda ızgara + salata + "
                            "az pilav/ekmek seçmek bakiyeni korur.")
        if "spor" in soru_k or "antrenman" in soru_k:
            parcalar.append("Antrenmandan 1-2 saat önce karbonhidrat + biraz protein, sonrasında "
                            "20-40 g protein içeren bir öğün iyi bir başlangıçtır.")
    neden = "Gemini'ye ulaşılamadığı" if anahtar_var else "Gemini API anahtarı girilmediği"
    parcalar.append(f"_({neden} için bu cevap çevrimdışı kurallarla üretildi.)_")
    return "\n\n".join(parcalar)


def sohbet_cevapla(api_key: str | None, gecmis: list[dict], baglam: str, kalan: Makrolar,
                   kisitlamalar: list[str], sevilmeyenler: list[str]) -> tuple[str, str | None]:
    """Önce Gemini'yi dener; olmazsa çevrimdışı cevap verir. Dönüş: (cevap, hata mesajı)."""
    anahtar = api_anahtari_bul(api_key)
    son_soru = gecmis[-1]["icerik"] if gecmis else ""
    if anahtar:
        try:
            return gemini_sohbet(anahtar, gecmis, baglam), None
        except Exception as e:
            return (cevrimdisi_cevap(son_soru, kalan, kisitlamalar, sevilmeyenler, anahtar_var=True),
                    f"Gemini isteği başarısız ({_hata_metni(e)})")
    return cevrimdisi_cevap(son_soru, kalan, kisitlamalar, sevilmeyenler), None
