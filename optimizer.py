"""AI Diyetisyen - besin kombinasyonu optimizasyonu (doğrusal programlama).
Geliştiren: Aykan Sanal (Görsel Programlama I, Aralık 2026)

Soru: "besinler.csv"deki Türk mutfağı besinlerinden hangilerini kaçar gram seçersem
bir öğünün kalori, protein, karbonhidrat ve yağ hedefine EN YAKIN olurum?

Bu bir Karışık Tamsayılı Doğrusal Programlama (MILP) problemidir; SciPy'nin
scipy.optimize.milp fonksiyonu (HiGHS çözücüsü) ile çözülür.

Değişkenler (n = aday besin sayısı):
  x_i  >= 0      : i. besinden kaç "100 gram" alınacağı (sürekli)
  y_i  ∈ {0, 1}  : i. besin menüde var mı (ikili / tamsayı)
  s+_k, s-_k >= 0: k. besin öğesinde hedefin üstünde / altında kalan miktar (sapma)

Amaç (en küçüklenecek):
  Σ_k  ağırlık_k * (s+_k + s-_k) / hedef_k      -> hedeflerden yüzde olarak toplam sapma
  + 0.002 * Σ_i y_i                             -> eşit durumda daha az çeşitli tabağı tercih et

Kısıtlar:
  Σ_i değer_ik * x_i - s+_k + s-_k = hedef_k    (her besin öğesi k için: kalori, P, K, Y)
  x_i <= max_i * y_i  ve  x_i >= min_i * y_i     (seçilmeyen besin 0 g, seçilen gerçekçi porsiyonda)
  en_az <= Σ y_i <= en_çok                       (bir öğünde kaç çeşit olacağı)
  Σ_(i ∈ grup) y_i <= 1                          (aynı gruptan tek besin: iki ekmek, iki ana yemek yok)
  Öğle/akşamda en az bir ana yemek (et, baklagil veya sebze yemeği)
"""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from calculator import Makrolar

VERI_DOSYASI = Path(__file__).with_name("besinler.csv")

BESIN_OGELERI = ["kalori", "protein", "karb", "yag"]
# Protein biraz daha önemli tutulur (kas koruma); diğerleri eşit
AGIRLIKLAR = {"kalori": 1.0, "protein": 1.3, "karb": 1.0, "yag": 1.0}

# Öğün adı -> CSV'deki kod ve çeşit sayısı sınırları
OGUN_AYARLARI = {
    "Kahvaltı": {"kod": "K", "en_az": 3, "en_cok": 5},
    "Öğle": {"kod": "O", "en_az": 2, "en_cok": 4},
    "Akşam": {"kod": "A", "en_az": 2, "en_cok": 4},
    "Ara Öğün": {"kod": "S", "en_az": 1, "en_cok": 2},
}
ANA_YEMEK_GRUPLARI = {"et", "baklagil", "sebze_yemek"}

# Kenar çubuğundaki seçenek -> dışlanacak etiketler
KISITLAMA_ETIKETLERI = {
    "Vejetaryen": {"et", "balik"},
    "Vegan": {"et", "balik", "sut", "yumurta", "bal"},
    "Glutensiz (çölyak)": {"gluten"},
    "Laktozsuz": {"sut"},
    "Kuruyemiş alerjisi": {"kuruyemis"},
    "Yumurta alerjisi": {"yumurta"},
    "Deniz ürünü alerjisi": {"balik"},
    "Susam alerjisi": {"susam"},
}


def besinleri_yukle() -> pd.DataFrame:
    """CSV'yi Pandas DataFrame olarak okur (değerler 100 g içindir)."""
    df = pd.read_csv(VERI_DOSYASI, keep_default_na=False)
    for sutun in BESIN_OGELERI + ["min_g", "max_g"]:
        df[sutun] = pd.to_numeric(df[sutun])
    df["etiket_kumesi"] = df["etiketler"].apply(lambda s: set(filter(None, s.split("|"))))
    return df


def uygun_besinler(df: pd.DataFrame, kisitlamalar: list[str], sevilmeyenler: list[str]) -> pd.DataFrame:
    """Diyet kısıtı/alerjiye takılan ve kullanıcının sevmediği besinleri çıkarır.
    Sevilmeyenler serbest metindir: "patlıcan, balık" gibi; besin adında geçen her kelime elenir.
    """
    yasak_etiketler = set()
    for k in kisitlamalar:
        yasak_etiketler |= KISITLAMA_ETIKETLERI.get(k, set())

    maske = df["etiket_kumesi"].apply(lambda e: not (e & yasak_etiketler))
    for kelime in sevilmeyenler:
        kelime = kelime.strip().casefold()
        if kelime:
            maske &= ~df["ad"].str.casefold().str.contains(kelime, regex=False)
    return df[maske].reset_index(drop=True)


def ogun_optimize_et(adaylar: pd.DataFrame, hedef: Makrolar, ogun: str,
                     zaman_siniri: float = 5.0) -> pd.DataFrame | None:
    """Tek bir öğün için MILP kurar ve çözer. Sonuç: seçilen besinler ve gramajları."""
    ayar = OGUN_AYARLARI[ogun]
    aday = adaylar[adaylar["ogunler"].str.split("|").apply(lambda l: ayar["kod"] in l)].reset_index(drop=True)
    n = len(aday)
    if n == 0:
        return None

    hedefler = np.array([hedef.kalori, hedef.protein_g, hedef.karb_g, hedef.yag_g], dtype=float)
    hedefler = np.maximum(hedefler, 1.0)  # sıfıra bölmeyi önle
    degerler = aday[BESIN_OGELERI].to_numpy(dtype=float)   # n x 4, 100 g başına
    min_100 = aday["min_g"].to_numpy(dtype=float) / 100
    max_100 = aday["max_g"].to_numpy(dtype=float) / 100

    # Değişken sırası: [x_0..x_{n-1}, y_0..y_{n-1}, s+_0..s+_3, s-_0..s-_3]
    toplam = 2 * n + 8
    ix = lambda i: i
    iy = lambda i: n + i
    isp = lambda k: 2 * n + k
    isn = lambda k: 2 * n + 4 + k

    # Amaç fonksiyonu katsayıları
    c = np.zeros(toplam)
    for k, oge in enumerate(BESIN_OGELERI):
        c[isp(k)] = c[isn(k)] = AGIRLIKLAR[oge] / hedefler[k]
    c[n:2 * n] = 0.002

    satirlar, alt, ust = [], [], []

    def kisit(katsayilar: dict[int, float], lb: float, ub: float):
        satir = np.zeros(toplam)
        for j, v in katsayilar.items():
            satir[j] = v
        satirlar.append(satir)
        alt.append(lb)
        ust.append(ub)

    # 1) Besin öğesi denge kısıtları (eşitlik: lb = ub = hedef)
    for k in range(4):
        katsayilar = {ix(i): degerler[i, k] for i in range(n)}
        katsayilar[isp(k)] = -1.0
        katsayilar[isn(k)] = 1.0
        kisit(katsayilar, hedefler[k], hedefler[k])

    # 2) Porsiyon sınırları: x_i - max*y_i <= 0  ve  x_i - min*y_i >= 0
    for i in range(n):
        kisit({ix(i): 1.0, iy(i): -max_100[i]}, -np.inf, 0.0)
        kisit({ix(i): 1.0, iy(i): -min_100[i]}, 0.0, np.inf)

    # 3) Çeşit sayısı
    en_cok = min(ayar["en_cok"], n)
    en_az = min(ayar["en_az"], en_cok)
    kisit({iy(i): 1.0 for i in range(n)}, en_az, en_cok)

    # 4) Aynı gruptan en fazla bir besin
    for grup, indeksler in aday.groupby("grup").groups.items():
        if grup and len(indeksler) > 1:
            kisit({iy(i): 1.0 for i in indeksler}, -np.inf, 1.0)

    # 5) Öğle ve akşamda en az bir ana yemek (aday varsa)
    if ogun in ("Öğle", "Akşam"):
        ana = [i for i in range(n) if aday.at[i, "grup"] in ANA_YEMEK_GRUPLARI]
        if ana:
            kisit({iy(i): 1.0 for i in ana}, 1.0, np.inf)

    butunluk = np.zeros(toplam)
    butunluk[n:2 * n] = 1  # y değişkenleri tamsayı
    alt_sinir = np.zeros(toplam)
    ust_sinir = np.full(toplam, np.inf)
    ust_sinir[:n] = max_100
    ust_sinir[n:2 * n] = 1

    sonuc = milp(
        c=c,
        constraints=LinearConstraint(np.array(satirlar), alt, ust),
        integrality=butunluk,
        bounds=Bounds(alt_sinir, ust_sinir),
        options={"time_limit": zaman_siniri},
    )
    if sonuc.x is None:
        return None

    x = sonuc.x[:n]
    y = sonuc.x[n:2 * n]
    secilen = [i for i in range(n) if y[i] > 0.5 and x[i] > 1e-6]
    satirlar_sonuc = []
    for i in secilen:
        # Mutfakta tartılabilir olsun diye 5 g'a yuvarla (porsiyon sınırları içinde kalarak)
        gram = float(np.clip(round(x[i] * 100 / 5) * 5, aday.at[i, "min_g"], aday.at[i, "max_g"]))
        oran = gram / 100
        satirlar_sonuc.append({
            "Besin": aday.at[i, "ad"],
            "Gram": int(gram),
            "Kalori": round(aday.at[i, "kalori"] * oran),
            "Protein (g)": round(aday.at[i, "protein"] * oran, 1),
            "Karbonhidrat (g)": round(aday.at[i, "karb"] * oran, 1),
            "Yağ (g)": round(aday.at[i, "yag"] * oran, 1),
        })
    return pd.DataFrame(satirlar_sonuc)


def gunluk_plan(ogun_hedefleri: dict[str, Makrolar], kisitlamalar: list[str],
                sevilmeyenler: list[str]) -> dict[str, pd.DataFrame]:
    """Bütün öğünleri sırayla optimize eder. Bir öğünde seçilen besin sonraki öğünlerde
    tekrar seçilmesin diye aday listesinden çıkarılır (gün içinde çeşitlilik)."""
    adaylar = uygun_besinler(besinleri_yukle(), kisitlamalar, sevilmeyenler)
    plan = {}
    for ogun, hedef in ogun_hedefleri.items():
        tablo = ogun_optimize_et(adaylar, hedef, ogun)
        plan[ogun] = tablo if tablo is not None else pd.DataFrame()
        if tablo is not None and not tablo.empty:
            adaylar = adaylar[~adaylar["ad"].isin(tablo["Besin"])].reset_index(drop=True)
    return plan


def tablo_toplami(tablo: pd.DataFrame) -> Makrolar:
    """Bir öğün tablosunun toplam kalori ve makroları."""
    if tablo is None or tablo.empty:
        return Makrolar(0, 0, 0, 0)
    return Makrolar(float(tablo["Kalori"].sum()), float(tablo["Protein (g)"].sum()),
                    float(tablo["Karbonhidrat (g)"].sum()), float(tablo["Yağ (g)"].sum()))


def sapma_yuzdesi(gercek: Makrolar, hedef: Makrolar) -> dict[str, float]:
    """Optimizasyon sonucunun hedeften yüzde kaç saptığı (rapor ve arayüz için)."""
    cift = [("Kalori", gercek.kalori, hedef.kalori), ("Protein", gercek.protein_g, hedef.protein_g),
            ("Karbonhidrat", gercek.karb_g, hedef.karb_g), ("Yağ", gercek.yag_g, hedef.yag_g)]
    return {ad: (g - h) / h * 100 if h else 0.0 for ad, g, h in cift}


if __name__ == "__main__":
    # Komut satırından hızlı deneme: python optimizer.py
    from calculator import Profil, tam_rapor

    ornek = Profil(25, "Erkek", 180, 80, "Orta aktif (haftada 3-5 gün spor)", "Kilo Verme")
    rapor = tam_rapor(ornek)
    plan = gunluk_plan(rapor["ogunler"], [], [])
    for ogun, tablo in plan.items():
        toplam = tablo_toplami(tablo)
        print(f"\n== {ogun} (hedef {rapor['ogunler'][ogun].yuvarla()}) ==")
        print(tablo.to_string(index=False))
        print("Toplam:", toplam.yuvarla(), "| sapma %:",
              {k: round(v, 1) for k, v in sapma_yuzdesi(toplam, rapor["ogunler"][ogun]).items()})
