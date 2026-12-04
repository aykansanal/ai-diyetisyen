"""AI Diyetisyen - beslenme hesaplama motoru.
Geliştiren: Aykan Sanal (Görsel Programlama I, Aralık 2026)

Bu dosyada yapay zekâ yok; hepsi bilinen formüllerle yapılan hesaplamadır:
  1) BMR  (Bazal Metabolizma Hızı)      -> Mifflin-St Jeor denklemi
  2) TDEE (Toplam Günlük Enerji Harcaması) -> BMR x aktivite çarpanı
  3) Hedef kalori                          -> kilo verme: TDEE-500, koruma: TDEE, kas: TDEE+300
  4) Makro dağılımı                        -> protein g/kg, yağ % kalori, karbonhidrat = kalan kalori
  5) Öğünlere bölme                        -> kahvaltı / öğle / akşam / ara öğün oranları
  6) 12 haftalık kilo projeksiyonu         -> 7700 kcal = 1 kg yağ kuralı

Enerji karşılıkları: 1 g protein = 4 kcal, 1 g karbonhidrat = 4 kcal, 1 g yağ = 9 kcal.
"""

from dataclasses import dataclass

import pandas as pd

# Aktivite düzeyi -> çarpan (1.2 ile 1.9 arası, literatürde yaygın kullanılan değerler)
AKTIVITE_CARPANLARI = {
    "Sedanter (masa başı, spor yok)": 1.2,
    "Az aktif (haftada 1-3 gün hafif spor)": 1.375,
    "Orta aktif (haftada 3-5 gün spor)": 1.55,
    "Çok aktif (haftada 6-7 gün spor)": 1.725,
    "Sporcu (günde 2 antrenman / ağır iş)": 1.9,
}

HEDEFLER = ["Kilo Verme", "Kilo Koruma", "Kas Kazanımı"]

# Hedefe göre günlük kalori farkı (kcal)
KALORI_FARKI = {"Kilo Verme": -500, "Kilo Koruma": 0, "Kas Kazanımı": 300}

# Hedefe göre protein (gram / kg vücut ağırlığı).
# Kilo verirken kası korumak, kas kazanırken de yapımı desteklemek için yüksek tutulur.
PROTEIN_G_KG = {"Kilo Verme": 2.0, "Kilo Koruma": 1.6, "Kas Kazanımı": 1.8}

# Hedefe göre yağın toplam kaloriden payı (belgedeki %25-30 aralığı)
YAG_ORANI = {"Kilo Verme": 0.25, "Kilo Koruma": 0.30, "Kas Kazanımı": 0.25}

# Günlük kalorinin öğünlere dağılımı (toplam 1.0)
OGUN_ORANLARI = {"Kahvaltı": 0.25, "Öğle": 0.35, "Akşam": 0.30, "Ara Öğün": 0.10}

# Sağlık açısından altına inilmemesi önerilen günlük kalori alt sınırı
MIN_KALORI = {"Erkek": 1500, "Kadın": 1200}

KCAL_PROTEIN = 4
KCAL_KARB = 4
KCAL_YAG = 9
KCAL_PER_KG_YAG = 7700  # 1 kg vücut yağı yaklaşık 7700 kcal


@dataclass
class Profil:
    """Kullanıcının kenar çubuğundan girdiği bilgiler."""
    yas: int
    cinsiyet: str      # "Erkek" / "Kadın"
    boy_cm: float
    kilo_kg: float
    aktivite: str      # AKTIVITE_CARPANLARI anahtarlarından biri
    hedef: str         # HEDEFLER listesinden biri


@dataclass
class Makrolar:
    """Bir gün ya da bir öğün için kalori ve makro hedefleri."""
    kalori: float
    protein_g: float
    karb_g: float
    yag_g: float

    def yuvarla(self) -> "Makrolar":
        return Makrolar(round(self.kalori), round(self.protein_g), round(self.karb_g), round(self.yag_g))

    def sozluk(self) -> dict:
        return {"kalori": self.kalori, "protein_g": self.protein_g,
                "karb_g": self.karb_g, "yag_g": self.yag_g}


def bmr_hesapla(p: Profil) -> float:
    """Mifflin-St Jeor denklemi.
    Erkek: (10 x kilo) + (6.25 x boy) - (5 x yaş) + 5
    Kadın: (10 x kilo) + (6.25 x boy) - (5 x yaş) - 161
    """
    temel = 10 * p.kilo_kg + 6.25 * p.boy_cm - 5 * p.yas
    return temel + 5 if p.cinsiyet == "Erkek" else temel - 161


def tdee_hesapla(p: Profil) -> float:
    """Günlük toplam harcama = BMR x aktivite çarpanı."""
    return bmr_hesapla(p) * AKTIVITE_CARPANLARI[p.aktivite]


def vki_hesapla(p: Profil) -> tuple[float, str]:
    """Vücut kitle indeksi = kilo / boy(m)^2 ve Dünya Sağlık Örgütü sınıfı."""
    vki = p.kilo_kg / (p.boy_cm / 100) ** 2
    if vki < 18.5:
        sinif = "Zayıf"
    elif vki < 25:
        sinif = "Normal"
    elif vki < 30:
        sinif = "Fazla kilolu"
    else:
        sinif = "Obez"
    return vki, sinif


def hedef_kalori_hesapla(p: Profil) -> tuple[float, bool]:
    """Hedefe göre günlük kalori. İkinci değer, güvenli alt sınıra çekilip çekilmediğidir."""
    kalori = tdee_hesapla(p) + KALORI_FARKI[p.hedef]
    alt_sinir = MIN_KALORI[p.cinsiyet]
    if kalori < alt_sinir:
        return float(alt_sinir), True
    return kalori, False


def protein_referans_kilo(p: Profil) -> float:
    """Protein hesabında kullanılan kilo.
    Yağ dokusu proteine ihtiyaç duymadığı için VKİ 25'in üstündeki kişilerde toplam kilo
    yerine VKİ 25'e karşılık gelen kilo kullanılır (yoksa 120 kg biri için 240 g gibi
    gereksiz yüksek değerler çıkar).
    """
    vki25_kilo = 25 * (p.boy_cm / 100) ** 2
    return min(p.kilo_kg, vki25_kilo)


def makro_hesapla(p: Profil) -> Makrolar:
    """Günlük makro hedefleri.
    1) Protein = referans kilo x (hedefe göre g/kg)
    2) Yağ     = hedef kalori x yağ oranı / 9
    3) Karbonhidrat = (hedef kalori - protein kcal - yağ kcal) / 4
    """
    kalori, _ = hedef_kalori_hesapla(p)
    protein = protein_referans_kilo(p) * PROTEIN_G_KG[p.hedef]
    yag = kalori * YAG_ORANI[p.hedef] / KCAL_YAG
    kalan_kcal = kalori - protein * KCAL_PROTEIN - yag * KCAL_YAG

    # Çok kilolu ve düşük kalorili durumda protein kalorinin çoğunu yiyebilir;
    # karbonhidrat en az 50 g kalsın diye protein kaloriyi en fazla %35 alacak şekilde sınırlanır.
    if kalan_kcal < 50 * KCAL_KARB:
        protein = min(protein, kalori * 0.35 / KCAL_PROTEIN)
        kalan_kcal = kalori - protein * KCAL_PROTEIN - yag * KCAL_YAG
    karb = max(kalan_kcal, 0) / KCAL_KARB
    return Makrolar(kalori, protein, karb, yag)


def ogunlere_bol(gunluk: Makrolar) -> dict[str, Makrolar]:
    """Günlük hedefi OGUN_ORANLARI'na göre öğünlere böler (yapay zekâya kısıt olarak gider)."""
    return {
        ogun: Makrolar(gunluk.kalori * oran, gunluk.protein_g * oran,
                       gunluk.karb_g * oran, gunluk.yag_g * oran)
        for ogun, oran in OGUN_ORANLARI.items()
    }


def makro_kalori_paylari(m: Makrolar) -> dict[str, float]:
    """Donut grafiği için makroların kaloriye çevrilmiş halleri."""
    return {
        "Protein": m.protein_g * KCAL_PROTEIN,
        "Karbonhidrat": m.karb_g * KCAL_KARB,
        "Yağ": m.yag_g * KCAL_YAG,
    }


def kilo_projeksiyonu(p: Profil, hafta: int = 12) -> pd.DataFrame:
    """12 haftalık tahmini kilo değişimi (7700 kcal = 1 kg kuralı).

    Günlük kalori hedefi sabit tutulur; ama kişi kilo verdikçe/aldıkça harcaması da
    değişir. Bu yüzden her hafta TDEE yeni kiloyla yeniden hesaplanır (uyarlanır):
        haftalık fark (kcal) = (hedef kalori - o haftaki TDEE) x 7
        kilo değişimi (kg)   = haftalık fark / 7700
    Sabit açıkla yapılan basit hesap da karşılaştırma için ayrı sütunda verilir.
    """
    hedef_kalori, _ = hedef_kalori_hesapla(p)
    ilk_fark = hedef_kalori - tdee_hesapla(p)

    satirlar = []
    kilo = p.kilo_kg
    for h in range(hafta + 1):
        basit = p.kilo_kg + ilk_fark * 7 * h / KCAL_PER_KG_YAG
        satirlar.append({"Hafta": h, "Tahmini Kilo (kg)": round(kilo, 2),
                         "Sabit Açıkla (kg)": round(basit, 2)})
        guncel = Profil(p.yas, p.cinsiyet, p.boy_cm, kilo, p.aktivite, p.hedef)
        haftalik_fark = (hedef_kalori - tdee_hesapla(guncel)) * 7
        kilo += haftalik_fark / KCAL_PER_KG_YAG
    return pd.DataFrame(satirlar)


def tam_rapor(p: Profil) -> dict:
    """Arayüzün ve yapay zekânın ihtiyaç duyduğu bütün sayılar tek sözlükte."""
    gunluk = makro_hesapla(p)
    kalori, alt_sinira_cekildi = hedef_kalori_hesapla(p)
    vki, vki_sinif = vki_hesapla(p)
    return {
        "bmr": bmr_hesapla(p),
        "tdee": tdee_hesapla(p),
        "hedef_kalori": kalori,
        "alt_sinira_cekildi": alt_sinira_cekildi,
        "vki": vki,
        "vki_sinif": vki_sinif,
        "gunluk": gunluk,
        "ogunler": ogunlere_bol(gunluk),
        "projeksiyon": kilo_projeksiyonu(p),
    }


if __name__ == "__main__":
    # Komut satırından hızlı deneme: python calculator.py
    ornek = Profil(25, "Erkek", 180, 80, "Orta aktif (haftada 3-5 gün spor)", "Kilo Verme")
    r = tam_rapor(ornek)
    print(f"BMR: {r['bmr']:.0f} kcal | TDEE: {r['tdee']:.0f} kcal | Hedef: {r['hedef_kalori']:.0f} kcal")
    print("Günlük:", r["gunluk"].yuvarla())
    for ad, m in r["ogunler"].items():
        print(f"  {ad}: {m.yuvarla()}")
    print(r["projeksiyon"].tail(3).to_string(index=False))
