"""AI Diyetisyen - Streamlit arayüzü.
Geliştiren: Aykan Sanal (Görsel Programlama I, Aralık 2026)

Çalıştırma:  streamlit run app.py

Ekran yerleşimi (Figma "Health & Fitness Dashboard" estetiği):
  Sol panel (st.sidebar) : profil, aktivite, hedef, diyet kısıtları, sevilmeyenler, Gemini API anahtarı
  Üst                    : 4 özet kartı (kalori, protein, karbonhidrat, yağ) + ilerleme çubukları
  Orta sol               : Plotly makro donut grafiği + 12 haftalık kilo projeksiyonu
  Orta sağ               : günlük öğün kartları (Kahvaltı, Öğle, Akşam, Ara Öğün) + "Yedim" işareti
  Alt                    : st.chat_message tabanlı "AI Diyetisyen Asistanı"
  En alt                 : tıbbi sorumluluk reddi

Streamlit her etkileşimde betiği baştan çalıştırır; menü, sohbet ve "yedim"
işaretleri kaybolmasın diye st.session_state içinde tutulur.
"""

import html

import plotly.graph_objects as go
import streamlit as st

import ai_coach
import optimizer
from calculator import (AKTIVITE_CARPANLARI, HEDEFLER, OGUN_ORANLARI, PROTEIN_G_KG, Makrolar, Profil,
                        makro_kalori_paylari, protein_referans_kilo, tam_rapor)

# ---------------------------------------------------------------------------
# Sayfa ayarı ve tema
# ---------------------------------------------------------------------------
st.set_page_config(page_title="AI Diyetisyen", page_icon="🌿", layout="wide",
                   initial_sidebar_state="expanded")

RENK = {
    # "Taze & Doğal" paleti
    "arka": "#F7F3EA",      # krem zemin
    "kart": "#FFFDF8",      # sıcak beyaz kart
    "orman": "#2F5D46",     # ana renk: orman yeşili
    "koyu": "#1E3D2F",      # koyu orman (başlık bandı)
    "adacayi": "#8DB580",   # adaçayı / taze yaprak
    "kiremit": "#D9774B",   # protein
    "bal": "#E3A72F",       # karbonhidrat
    "zeytin": "#7E9A3B",    # yağ
    "yazi": "#1F2A22", "soluk": "#6E7466", "cizgi": "#E7DFCC",
}
MAKRO_RENK = {"Kalori": RENK["orman"], "Protein": RENK["kiremit"],
              "Karbonhidrat": RENK["bal"], "Yağ": RENK["zeytin"]}
OGUN_IKON = {"Kahvaltı": "☀️", "Öğle": "🥗", "Akşam": "🌙", "Ara Öğün": "🍑"}
# Her öğün kartının ikon baloncuğu için yumuşak zemin rengi
OGUN_TON = {"Kahvaltı": "#FBEFD2", "Öğle": "#E4EEDB", "Akşam": "#F6E2D6", "Ara Öğün": "#F3E6E9"}
YAZI = "'Outfit', 'Segoe UI', sans-serif"
BASLIK = "'Fraunces', Georgia, serif"
GOLGE = "0 1px 2px rgba(47,93,70,.06), 0 10px 28px -14px rgba(47,93,70,.28)"
GOLGE_YUKSEK = "0 2px 4px rgba(47,93,70,.08), 0 18px 36px -16px rgba(47,93,70,.38)"

CSS = f"""
<style>
/* ---------- Zemin: krem üstünde yumuşak yaprak ve şeftali lekeleri ---------- */
.stApp {{
    background:
      radial-gradient(900px 520px at 105% -8%, #E3EED9 0%, rgba(227,238,217,0) 62%),
      radial-gradient(760px 480px at -12% 108%, #FBE7CF 0%, rgba(251,231,207,0) 58%),
      {RENK['arka']};
    background-attachment: fixed;
}}
.block-container {{ padding-top: 3rem; padding-bottom: 2.5rem; max-width: 1320px; }}
h1, h2, h3, h4 {{ font-family: {BASLIK} !important; color: {RENK['yazi']}; letter-spacing: -0.015em; }}

/* ---------- Kenar çubuğu ---------- */
section[data-testid="stSidebar"] {{ border-right: 1px solid {RENK['cizgi']};
    box-shadow: 6px 0 30px -18px rgba(47,93,70,.25); }}
section[data-testid="stSidebar"] h2 {{ font-size: 1.45rem; }}
section[data-testid="stSidebar"] h3 {{ font-size: 1rem; margin: .9rem 0 .25rem; color: {RENK['orman']}; }}
.marka {{ display:flex; align-items:center; gap:.6rem; margin:.2rem 0 .2rem; }}
.marka-logo {{ width:42px; height:42px; border-radius:14px; display:flex; align-items:center; justify-content:center;
    background: linear-gradient(145deg, {RENK['adacayi']}, {RENK['orman']}); font-size:1.3rem;
    box-shadow: 0 8px 18px -8px rgba(47,93,70,.6); }}
.marka-ad {{ font-family:{BASLIK}; font-weight:700; font-size:1.3rem; color:{RENK['yazi']}; line-height:1.1; }}
.marka-alt {{ font-size:.78rem; color:{RENK['soluk']}; }}
.vki {{ display:flex; align-items:center; justify-content:space-between; background:#F3EEE1; border-radius:16px;
    padding:.7rem .9rem; margin-top:.3rem; }}
.vki b {{ font-family:{BASLIK}; font-size:1.4rem; color:{RENK['orman']}; }}
.vki span {{ font-size:.8rem; font-weight:600; color:{RENK['orman']}; background:#E4EEDB; padding:.2rem .6rem;
    border-radius:999px; }}

/* ---------- Başlık bandı (hero) ---------- */
.hero {{ position:relative; overflow:hidden; border-radius:28px; padding:1.6rem 1.9rem; margin-bottom:1.3rem;
    color:#F7F3EA; display:flex; justify-content:space-between; align-items:flex-end; gap:1.2rem; flex-wrap:wrap;
    background:
      radial-gradient(420px 220px at 92% 10%, rgba(141,181,128,.55) 0%, rgba(141,181,128,0) 70%),
      radial-gradient(300px 200px at 70% 120%, rgba(227,167,47,.35) 0%, rgba(227,167,47,0) 70%),
      linear-gradient(135deg, {RENK['koyu']} 0%, {RENK['orman']} 70%, #3F7458 100%);
    box-shadow: 0 24px 48px -28px rgba(30,61,47,.75); }}
.hero::after {{ content:"🌿"; position:absolute; right:-10px; top:-18px; font-size:7.5rem; opacity:.13;
    transform: rotate(-18deg); pointer-events:none; }}
.hero-ust {{ font-size:.8rem; font-weight:600; letter-spacing:.12em; text-transform:uppercase; color:#CFE3C4; }}
.hero h1 {{ color:#FFFCF5 !important; font-size:2.15rem; font-weight:700; margin:.25rem 0 .3rem; padding:0; line-height:1.15; }}
.hero p {{ margin:0; color:#DCE8D4; font-size:.98rem; }}
.hero-sag {{ display:flex; gap:.55rem; flex-wrap:wrap; position:relative; z-index:1; }}
.hap {{ background: rgba(255,252,245,.12); border:1px solid rgba(255,252,245,.22); backdrop-filter: blur(6px);
    border-radius:16px; padding:.55rem .85rem; min-width:92px; }}
.hap small {{ display:block; font-size:.7rem; color:#CFE3C4; letter-spacing:.06em; text-transform:uppercase; }}
.hap b {{ font-family:{BASLIK}; font-size:1.15rem; color:#FFFCF5; font-weight:600; }}
.rozet {{ display:inline-flex; align-items:center; gap:.35rem; padding:.32rem .8rem; border-radius:999px;
    font-size:.78rem; font-weight:600; background:#FFFCF5; color:{RENK['orman']}; margin-top:.8rem;
    box-shadow: 0 6px 14px -8px rgba(0,0,0,.4); }}

/* ---------- Kartlar (HTML kartları ve anahtarlı st.container'lar) ---------- */
.kart, div[class*="st-key-kart"], div[class*="st-key-ogun"] {{
    background: {RENK['kart']}; border-radius: 24px; border: 1px solid #EFE7D6; box-shadow: {GOLGE};
    transition: transform .25s ease, box-shadow .25s ease;
}}
div[class*="st-key-kart"], div[class*="st-key-ogun"] {{ padding: 1.15rem 1.25rem; }}
div[class*="st-key-ogun"]:hover, .ozet:hover {{ transform: translateY(-3px); box-shadow: {GOLGE_YUKSEK}; }}
.kart-baslik {{ font-family:{BASLIK}; font-weight:700; color:{RENK['yazi']}; font-size:1.12rem; margin-bottom:.1rem; }}
.kart-alt {{ color:{RENK['soluk']}; font-size:.84rem; }}
.bolum-baslik {{ font-family:{BASLIK}; font-weight:700; font-size:1.35rem; color:{RENK['yazi']}; }}

/* ---------- Özet kartları: halka ilerleme göstergesi ---------- */
.ozet {{ padding: 1.05rem 1.15rem; display:flex; align-items:center; justify-content:space-between; gap:.8rem; }}
.ozet-etiket {{ color:{RENK['soluk']}; font-size:.82rem; font-weight:600; letter-spacing:.02em; }}
.ozet-deger {{ font-family:{BASLIK}; font-size:1.85rem; font-weight:700; color:{RENK['yazi']}; line-height:1.1;
    margin:.25rem 0 .35rem; }}
.ozet-deger span {{ font-family:{YAZI}; font-size:.9rem; font-weight:500; color:{RENK['soluk']}; margin-left:.25rem; }}
.ozet-dip {{ font-size:.76rem; color:{RENK['soluk']}; line-height:1.45; white-space:nowrap; }}
.ozet-etiket {{ white-space:nowrap; }}
.ozet-dip b {{ color:{RENK['yazi']}; font-weight:600; }}
.halka {{ --p:0; --c:{RENK['orman']}; width:64px; height:64px; border-radius:50%; flex-shrink:0; position:relative;
    background: conic-gradient(var(--c) calc(var(--p) * 1%), #EFE8D8 0); display:grid; place-items:center; }}
.halka::before {{ content:""; position:absolute; inset:7px; border-radius:50%; background:{RENK['kart']}; }}
.halka span {{ position:relative; font-size:1.15rem; line-height:1; }}
.halka small {{ position:absolute; bottom:-8px; left:50%; transform:translateX(-50%); font-size:.68rem;
    font-weight:700; color:#FFFCF5; background:var(--c); padding:.1rem .45rem; border-radius:999px; }}

/* ---------- Öğün kartı içi ---------- */
.ogun-ust {{ display:flex; justify-content:space-between; align-items:center; gap:.7rem; }}
.ogun-sol {{ display:flex; align-items:center; gap:.75rem; }}
.ogun-ikon {{ width:46px; height:46px; border-radius:16px; display:grid; place-items:center; font-size:1.35rem; }}
.ogun-ad {{ font-size:.72rem; font-weight:700; text-transform:uppercase; letter-spacing:.12em; color:{RENK['zeytin']}; }}
.ogun-baslik {{ font-family:{BASLIK}; font-weight:600; color:{RENK['yazi']}; font-size:1.08rem; line-height:1.2; }}
.ogun-kcal {{ font-family:{BASLIK}; font-weight:700; color:{RENK['orman']}; font-size:1.3rem; white-space:nowrap; }}
.ogun-kcal small {{ font-family:{YAZI}; font-size:.75rem; color:{RENK['soluk']}; font-weight:500; }}
.besin-listesi {{ list-style:none; padding:0; margin:.8rem 0 .6rem; }}
.besin-listesi li {{ display:flex; align-items:baseline; gap:.5rem; padding:.34rem 0; font-size:.9rem; color:#3A4237; }}
.besin-listesi li::before {{ content:""; width:7px; height:7px; border-radius:50%; background:{RENK['adacayi']};
    flex-shrink:0; transform: translateY(-1px); }}
.besin-listesi .ad {{ white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.besin-listesi .miktar {{ color:{RENK['soluk']}; font-size:.82rem; white-space:nowrap; }}
.besin-listesi .nokta {{ flex:1; border-bottom: 2px dotted #E2D9C4; transform: translateY(-4px); min-width:12px; }}
.besin-listesi .kcal {{ color:{RENK['soluk']}; white-space:nowrap; font-size:.85rem; }}
.cipler {{ display:flex; gap:.4rem; flex-wrap:wrap; margin-bottom:.4rem; }}
.cip {{ font-size:.75rem; font-weight:600; padding:.24rem .65rem; border-radius:999px; }}
.hazirlama {{ font-size:.82rem; color:{RENK['soluk']}; margin:.25rem 0 0; font-style:italic; }}

/* ---------- Bilgi kutuları ---------- */
.ipucu {{ display:flex; gap:.6rem; align-items:center; background: linear-gradient(90deg,#E8F1E0,#F4F0E2);
    color:{RENK['koyu']}; border-radius:18px; padding:.8rem 1rem; font-size:.9rem; margin:.4rem 0 .9rem;
    border:1px solid #DCE8D2; }}
.uyari {{ display:flex; gap:.9rem; align-items:flex-start; background:#FBF3E6; border:1px solid #F0DDBE;
    color:#7A4A1F; border-radius:24px; padding:1.1rem 1.3rem; font-size:.9rem; margin-top:1.6rem; line-height:1.55; }}
.uyari .uyari-ikon {{ font-size:1.5rem; line-height:1; }}
.alt-yazi {{ text-align:center; color:#A39C8B; font-size:.76rem; margin-top:.9rem; }}

/* ---------- Butonlar: hap biçimi, yumuşak gölge, üstüne gelince kalkma ---------- */
.stButton > button {{ font-weight:600; padding:.5rem 1.1rem; border:1px solid #E3D9C3; background:{RENK['kart']};
    color:{RENK['orman']}; box-shadow: 0 1px 2px rgba(47,93,70,.06), 0 6px 14px -10px rgba(47,93,70,.35);
    transition: transform .18s ease, box-shadow .18s ease, background .18s ease; }}
.stButton > button:hover {{ transform: translateY(-2px); background:#F1F6EC; border-color:{RENK['adacayi']};
    color:{RENK['koyu']}; box-shadow: 0 12px 22px -12px rgba(47,93,70,.45); }}
.stButton > button:active {{ transform: translateY(0); box-shadow: 0 2px 6px -2px rgba(47,93,70,.35); }}
.stButton > button[kind="primary"] {{ background: linear-gradient(135deg, #3F7A5A 0%, {RENK['orman']} 55%, {RENK['koyu']} 100%);
    color:#FFFCF5; border:none; box-shadow: 0 10px 22px -10px rgba(30,61,47,.75), inset 0 1px 0 rgba(255,255,255,.18); }}
.stButton > button[kind="primary"]:hover {{ color:#FFFFFF; filter: brightness(1.07);
    box-shadow: 0 16px 28px -12px rgba(30,61,47,.8), inset 0 1px 0 rgba(255,255,255,.2); }}

/* ---------- Form öğeleri ---------- */
div[data-baseweb="input"], div[data-baseweb="select"] > div, div[data-baseweb="base-input"] {{
    box-shadow: 0 1px 2px rgba(47,93,70,.05); }}
div[data-testid="stExpander"] details {{ background:{RENK['kart']}; border-radius:20px !important;
    border:1px solid #EFE7D6 !important; box-shadow:{GOLGE}; }}
div[data-testid="stExpander"] summary {{ font-weight:600; color:{RENK['orman']}; }}
div[data-testid="stMetric"] {{ background:#F7F3EA; border-radius:18px; padding:.8rem 1rem; }}
div[data-testid="stMetricValue"] {{ font-family:{BASLIK}; }}

/* ---------- Sohbet ---------- */
div[data-testid="stChatMessage"] {{ border-radius:20px; padding:.75rem 1rem; background:#F7F3EA;
    border:1px solid #EEE6D4; }}
div[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {{ background:#E6EFDD;
    border-color:#D3E3C6; width:auto; max-width:86%; margin-left:auto; }}
div[data-testid="stChatMessage"]:has([aria-label="Chat message from assistant"]) {{ background:#FFFCF5;
    width:auto; max-width:94%; box-shadow: 0 8px 20px -16px rgba(47,93,70,.4); }}
div[data-testid="stChatInput"] > div {{ border-radius:999px !important; box-shadow:{GOLGE};
    border:1px solid #E3D9C3 !important; background:{RENK['kart']}; }}
div[data-testid="stChatInput"] button {{ border-radius:999px !important; background:{RENK['orman']} !important;
    color:#FFFCF5 !important; }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Yardımcı fonksiyonlar
# ---------------------------------------------------------------------------
def e(metin) -> str:
    """Yapay zekâdan gelen metni HTML'e güvenle yazmak için kaçış (escape)."""
    return html.escape(str(metin))


def sayi(x: float) -> str:
    """Binlik ayırıcısı nokta olan Türkçe sayı yazımı: 2247 -> 2.247"""
    return f"{x:,.0f}".replace(",", ".")


def ozet_karti(etiket: str, ikon: str, renk: str, hedef: float, yenen: float, birim: str) -> str:
    """Üstteki dört özet kartından biri: hedef, yenen/kalan ve halka biçimli ilerleme."""
    yuzde = min(yenen / hedef, 1.0) * 100 if hedef else 0
    kalan = max(hedef - yenen, 0)
    return f"""
    <div class="kart ozet">
      <div>
        <div class="ozet-etiket">{etiket}</div>
        <div class="ozet-deger">{sayi(hedef)}<span>{birim}</span></div>
        <div class="ozet-dip">Yenen <b>{sayi(yenen)}</b> {birim}<br>Kalan <b>{sayi(kalan)}</b> {birim}</div>
      </div>
      <div class="halka" style="--p:{yuzde:.1f};--c:{renk}"><span>{ikon}</span><small>%{yuzde:.0f}</small></div>
    </div>"""


def ogun_karti_html(o: dict, hedef: Makrolar | None) -> str:
    """AI ya da optimizasyon menüsündeki bir öğünün kart içeriği."""
    besinler = "".join(
        f"<li><span class='ad'>{e(b.get('ad', ''))}</span><span class='miktar'>{e(b.get('miktar', ''))}</span>"
        f"<span class='nokta'></span><span class='kcal'>{e(b.get('kalori', ''))} kcal</span></li>"
        for b in o.get("besinler", []))
    hedef_yazi = f"hedef {hedef.kalori:.0f}" if hedef else ""
    cipler = "".join(
        f'<span class="cip" style="background:{renk}1F;color:{renk}">{ad} {deger} g</span>'
        for ad, deger, renk in [("Protein", o.get("protein_g", 0), RENK["kiremit"]),
                                ("Karb", o.get("karb_g", 0), "#B7841F"),
                                ("Yağ", o.get("yag_g", 0), RENK["zeytin"])])
    ogun = o.get("ogun", "")
    return f"""
    <div class="ogun-ust">
      <div class="ogun-sol">
        <div class="ogun-ikon" style="background:{OGUN_TON.get(ogun, '#EFE8D8')}">{OGUN_IKON.get(ogun, '🍴')}</div>
        <div><div class="ogun-ad">{e(ogun)}</div><div class="ogun-baslik">{e(o.get('baslik', ''))}</div></div>
      </div>
      <div style="text-align:right"><div class="ogun-kcal">{e(o.get('kalori', 0))}<small> kcal</small></div>
           <div class="kart-alt">{hedef_yazi}</div></div>
    </div>
    <ul class="besin-listesi">{besinler}</ul>
    <div class="cipler">{cipler}</div>
    <p class="hazirlama">{e(o.get('hazirlama', ''))}</p>"""


def ogun_makrosu(o: dict) -> Makrolar:
    return Makrolar(float(o.get("kalori", 0)), float(o.get("protein_g", 0)),
                    float(o.get("karb_g", 0)), float(o.get("yag_g", 0)))


def grafik_duzeni(fig: go.Figure, yukseklik: int) -> go.Figure:
    fig.update_layout(
        height=yukseklik, margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Outfit, Segoe UI, sans-serif", color=RENK["yazi"], size=12),
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, xanchor="center", x=0.5),
        hoverlabel=dict(font_family="Outfit, Segoe UI, sans-serif", bgcolor="#FFFDF8",
                        bordercolor=RENK["cizgi"]),
    )
    return fig


@st.cache_data(show_spinner=False)
def optimizasyon_plani(hedefler: tuple, kisitlamalar: tuple, sevilmeyenler: tuple) -> dict:
    """Aynı girdiler için optimizasyonu tekrar çözmemek üzere önbelleğe alınır."""
    ogun_hedefleri = {ad: Makrolar(*degerler) for ad, degerler in hedefler}
    return optimizer.gunluk_plan(ogun_hedefleri, list(kisitlamalar), list(sevilmeyenler))


# ---------------------------------------------------------------------------
# Sol panel: kullanıcı profili ve ayarlar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown('<div class="marka"><div class="marka-logo">🌿</div><div>'
                '<div class="marka-ad">AI Diyetisyen</div>'
                '<div class="marka-alt">Taze, dengeli, sana göre</div></div></div>', unsafe_allow_html=True)

    st.markdown("### Profil")
    c1, c2 = st.columns(2)
    yas = c1.number_input("Yaş", min_value=15, max_value=90, value=25, step=1)
    cinsiyet = c2.radio("Cinsiyet", ["Erkek", "Kadın"], horizontal=True)
    c3, c4 = st.columns(2)
    boy = c3.number_input("Boy (cm)", min_value=130, max_value=230, value=178, step=1)
    kilo = c4.number_input("Kilo (kg)", min_value=35.0, max_value=250.0, value=78.0, step=0.5, format="%.1f")
    aktivite = st.selectbox("Aktivite düzeyi", list(AKTIVITE_CARPANLARI), index=2)
    hedef = st.segmented_control("Hedef", HEDEFLER, default="Kilo Verme") or "Kilo Koruma"

    st.markdown("### Beslenme tercihleri")
    kisitlamalar = st.multiselect("Diyet / alerji", list(optimizer.KISITLAMA_ETIKETLERI),
                                  placeholder="Varsa seç")
    sevilmeyen_metin = st.text_input("Sevmediğin yiyecekler", placeholder="örn. patlıcan, ciğer, balık",
                                     help="Virgülle ayır. Bu kelimeleri içeren besinler menüye girmez.")
    sevilmeyenler = [s.strip() for s in sevilmeyen_metin.split(",") if s.strip()]

    st.markdown("### Yapay zekâ")
    api_key = st.text_input("Gemini API anahtarı", type="password",
                            help="Google AI Studio'dan ücretsiz alınabilir. Boş bırakırsan "
                                 "GEMINI_API_KEY ortam değişkenine bakılır; o da yoksa uygulama "
                                 "çevrimdışı (optimizasyon) modunda çalışır.")
    ai_aktif = ai_coach.api_anahtari_bul(api_key) is not None
    st.caption(f"🟢 Gemini hazır · {ai_coach.kullanilan_model(ai_coach.api_anahtari_bul(api_key))}"
               if ai_aktif else "⚪ Anahtar yok: çevrimdışı mod")

profil = Profil(int(yas), cinsiyet, float(boy), float(kilo), aktivite, hedef)
rapor = tam_rapor(profil)
gunluk: Makrolar = rapor["gunluk"]
ogun_hedefleri: dict[str, Makrolar] = rapor["ogunler"]

with st.sidebar:
    st.markdown("### Vücut kitle indeksi")
    st.markdown(f'<div class="vki"><b>{rapor["vki"]:.1f}</b><span>{rapor["vki_sinif"]}</span></div>',
                unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Menü durumu (session_state)
# ---------------------------------------------------------------------------
hedef_anahtari = tuple((ad, tuple(round(v, 2) for v in m.sozluk().values())) for ad, m in ogun_hedefleri.items())
imza = (hedef_anahtari, tuple(kisitlamalar), tuple(sevilmeyenler))

plan_hatasi = None
try:
    plan = optimizasyon_plani(hedef_anahtari, tuple(kisitlamalar), tuple(sevilmeyenler))
except Exception as hata:  # SciPy kurulu değilse vb.
    plan, plan_hatasi = None, str(hata)


def menuyu_ayarla(menu: dict, kaynak: str, hata: str | None):
    st.session_state.menu = menu
    st.session_state.menu_kaynak = kaynak
    st.session_state.menu_hatasi = hata
    st.session_state.menu_imza = imza
    for ogun in OGUN_ORANLARI:            # yeni menüde "yedim" işaretleri sıfırlanır
        st.session_state[f"yedim_{ogun}"] = False


# İlk açılışta ya da profil değiştiğinde (yapay zekâ menüsü yoksa) çevrimdışı menüyü hazırla.
# Gemini'ye yalnızca butonla gidilir; böylece her tıklamada API kotası harcanmaz.
if "menu" not in st.session_state or (st.session_state.menu_imza != imza
                                      and st.session_state.menu_kaynak != "gemini"):
    menuyu_ayarla(*ai_coach.menu_olustur(None, ogun_hedefleri, kisitlamalar, sevilmeyenler,
                                         yapay_zeka=False, plan=plan)[:3])

if "mesajlar" not in st.session_state:
    st.session_state.mesajlar = []

menu = st.session_state.menu
yenen = Makrolar(0, 0, 0, 0)
for o in menu.get("ogunler", []):
    if st.session_state.get(f"yedim_{o.get('ogun')}"):
        m = ogun_makrosu(o)
        yenen = Makrolar(yenen.kalori + m.kalori, yenen.protein_g + m.protein_g,
                         yenen.karb_g + m.karb_g, yenen.yag_g + m.yag_g)
kalan = Makrolar(max(gunluk.kalori - yenen.kalori, 0), max(gunluk.protein_g - yenen.protein_g, 0),
                 max(gunluk.karb_g - yenen.karb_g, 0), max(gunluk.yag_g - yenen.yag_g, 0))

# ---------------------------------------------------------------------------
# Başlık
# ---------------------------------------------------------------------------
kaynak = st.session_state.menu_kaynak
rozet_yazi = {"gemini": "✨ Gemini menüsü", "optimizasyon": "🧮 Optimizasyon menüsü",
              "demo": "📋 Demo menü"}[kaynak]
st.markdown(f"""
<div class="hero">
  <div style="position:relative;z-index:1">
    <div class="hero-ust">🌿 Bugünün beslenme planı</div>
    <h1>Taze başla, dengeli bitir.</h1>
    <p>{profil.hedef} hedefi · {profil.kilo_kg:g} kg · günlük {sayi(gunluk.kalori)} kcal</p>
    <span class="rozet">{rozet_yazi}</span>
  </div>
  <div class="hero-sag">
    <div class="hap"><small>BMR</small><b>{sayi(rapor['bmr'])}</b></div>
    <div class="hap"><small>TDEE</small><b>{sayi(rapor['tdee'])}</b></div>
    <div class="hap"><small>12 hafta</small><b>{f"{rapor['projeksiyon']['Tahmini Kilo (kg)'].iloc[-1]:.1f}".replace(".", ",")} kg</b></div>
  </div>
</div>""", unsafe_allow_html=True)

if rapor["alt_sinira_cekildi"]:
    st.warning(f"Hesaplanan kalori çok düşük çıktı; sağlık için güvenli alt sınır olan "
               f"{rapor['hedef_kalori']:.0f} kcal kullanılıyor.")

# ---------------------------------------------------------------------------
# Üst: 4 özet kartı
# ---------------------------------------------------------------------------
kartlar = [("Hedef Kalori", "🔥", RENK["orman"], gunluk.kalori, yenen.kalori, "kcal"),
           ("Protein", "🍗", RENK["kiremit"], gunluk.protein_g, yenen.protein_g, "g"),
           ("Karbonhidrat", "🌾", RENK["bal"], gunluk.karb_g, yenen.karb_g, "g"),
           ("Yağ", "🫒", RENK["zeytin"], gunluk.yag_g, yenen.yag_g, "g")]
for sutun, kart in zip(st.columns(4), kartlar):
    sutun.markdown(ozet_karti(*kart), unsafe_allow_html=True)

with st.expander("Hesaplama detayları: BMR, TDEE ve makro formülleri", icon="🧮"):
    d1, d2, d3 = st.columns(3)
    d1.metric("BMR (Mifflin-St Jeor)", f"{rapor['bmr']:.0f} kcal")
    d2.metric("TDEE (BMR × aktivite)", f"{rapor['tdee']:.0f} kcal",
              f"× {AKTIVITE_CARPANLARI[profil.aktivite]}", delta_color="off")
    d3.metric("Hedef kalori", f"{rapor['hedef_kalori']:.0f} kcal",
              f"{rapor['hedef_kalori'] - rapor['tdee']:+.0f} kcal", delta_color="off")
    sabit = "+ 5" if profil.cinsiyet == "Erkek" else "− 161"
    st.markdown(
        f"- **BMR** = 10 × {profil.kilo_kg:g} + 6,25 × {profil.boy_cm:g} − 5 × {profil.yas} {sabit} "
        f"= **{rapor['bmr']:.0f} kcal**\n"
        f"- **Protein** = {protein_referans_kilo(profil):.1f} kg × {PROTEIN_G_KG[profil.hedef]} g/kg = **{gunluk.protein_g:.0f} g** "
        f"({gunluk.protein_g * 4:.0f} kcal)\n"
        f"- **Yağ** = {gunluk.kalori:.0f} kcal × %{(gunluk.yag_g * 9 / gunluk.kalori) * 100:.0f} ÷ 9 "
        f"= **{gunluk.yag_g:.0f} g**\n"
        f"- **Karbonhidrat** = kalan kalori ÷ 4 = **{gunluk.karb_g:.0f} g**\n"
        f"- Öğün dağılımı: " + ", ".join(f"{o} %{int(r * 100)}" for o, r in OGUN_ORANLARI.items()))

st.write("")

# ---------------------------------------------------------------------------
# Orta: grafikler (sol) ve öğün kartları (sağ)
# ---------------------------------------------------------------------------
sol, sag = st.columns([1.05, 1], gap="large")

with sol:
    with st.container(key="kart_donut"):
        st.markdown('<div class="kart-baslik">Makro dağılımı</div>'
                    '<div class="kart-alt">Günlük kalorinin makrolara göre payı</div>',
                    unsafe_allow_html=True)
        paylar = makro_kalori_paylari(gunluk)
        gramlar = {"Protein": gunluk.protein_g, "Karbonhidrat": gunluk.karb_g, "Yağ": gunluk.yag_g}
        donut = go.Figure(go.Pie(
            labels=list(paylar), values=list(paylar.values()), hole=0.64, sort=False,
            marker=dict(colors=[RENK["kiremit"], RENK["bal"], RENK["zeytin"]],
                        line=dict(color=RENK["kart"], width=4)),
            customdata=[round(g) for g in gramlar.values()],
            texttemplate="%{percent:.0%}", textfont=dict(color="#FFFFFF", size=13),
            hovertemplate="<b>%{label}</b><br>%{customdata} g · %{value:.0f} kcal<extra></extra>",
        ))
        donut.add_annotation(text=f"<b>{sayi(gunluk.kalori)}</b><br><span style='font-size:12px;"
                                  f"color:{RENK['soluk']}'>kcal / gün</span>",
                             showarrow=False, font=dict(size=26, color=RENK["orman"], family="Fraunces, Georgia, serif"))
        st.plotly_chart(grafik_duzeni(donut, 290), width="stretch", config={"displayModeBar": False})

    with st.container(key="kart_projeksiyon"):
        proj = rapor["projeksiyon"]
        degisim = proj["Tahmini Kilo (kg)"].iloc[-1] - proj["Tahmini Kilo (kg)"].iloc[0]
        st.markdown('<div class="kart-baslik">12 haftalık tahmini kilo değişimi</div>'
                    f'<div class="kart-alt">7700 kcal ≈ 1 kg kuralı · 12 haftada '
                    f'<b>{degisim:+.1f} kg</b> (TDEE her hafta yeni kiloyla güncellenir)</div>',
                    unsafe_allow_html=True)
        cizgi = go.Figure()
        cizgi.add_trace(go.Scatter(
            x=proj["Hafta"], y=proj["Sabit Açıkla (kg)"], name="Sabit açıkla basit hesap",
            mode="lines", line=dict(color="#CFC5AE", width=2, dash="dot"),
            hovertemplate="Hafta %{x}: %{y:.1f} kg<extra>Basit</extra>"))
        cizgi.add_trace(go.Scatter(
            x=proj["Hafta"], y=proj["Tahmini Kilo (kg)"], name="Tahmini kilo",
            mode="lines+markers", line=dict(color=RENK["orman"], width=3, shape="spline"),
            marker=dict(size=8, color=RENK["kart"], line=dict(color=RENK["orman"], width=2.5)),
            fill="tonexty" if abs(degisim) > 0.05 else None, fillcolor="rgba(141,181,128,0.18)",
            hovertemplate="Hafta %{x}: <b>%{y:.1f} kg</b><extra></extra>"))
        cizgi.update_xaxes(title=None, dtick=2, showgrid=False, ticksuffix=". hf",
                           linecolor=RENK["cizgi"])
        cizgi.update_yaxes(title=None, ticksuffix=" kg", gridcolor="#F0EADC", zeroline=False)
        grafik_duzeni(cizgi, 290).update_layout(
            margin=dict(l=10, r=10, t=36, b=10),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
        st.plotly_chart(cizgi, width="stretch", config={"displayModeBar": False})

with sag:
    b1, b2 = st.columns([1.6, 1])
    b1.markdown('<div class="bolum-baslik">Bugünün menüsü</div>'
                '<div class="kart-alt">Yediğin öğünü işaretle; halkalar dolsun.</div>',
                unsafe_allow_html=True)
    if b2.button("✨ Menü oluştur" if ai_aktif else "🧮 Menüyü yenile", type="primary", width="stretch",
                 help="Gemini ile hedeflerine uygun yeni bir menü üret" if ai_aktif
                 else "Anahtar yok: menü doğrusal programlama ile yeniden hesaplanır"):
        with st.spinner("Menün hazırlanıyor..." if ai_aktif else "Hesaplanıyor..."):
            menuyu_ayarla(*ai_coach.menu_olustur(api_key, ogun_hedefleri, kisitlamalar, sevilmeyenler,
                                                 yapay_zeka=ai_aktif, plan=plan)[:3])
        st.rerun()

    if st.session_state.menu_hatasi:
        st.info(st.session_state.menu_hatasi, icon="ℹ️")
    if plan_hatasi:
        st.info(f"Optimizasyon çalışmadı: {plan_hatasi}", icon="ℹ️")
    if st.session_state.menu_imza != imza:
        st.warning("Profilin ya da tercihlerin değişti; yeni hedeflere göre menüyü yenile.", icon="🔄")
    if menu.get("gunun_ipucu"):
        st.markdown(f'<div class="ipucu"><span>🌱</span><span>{e(menu["gunun_ipucu"])}</span></div>',
                    unsafe_allow_html=True)

    for o in menu.get("ogunler", []):
        ogun_adi = o.get("ogun", "")
        anahtar = "ogun_" + "".join(ch for ch in ogun_adi if ch.isalnum())
        with st.container(key=anahtar):
            st.markdown(ogun_karti_html(o, ogun_hedefleri.get(ogun_adi)), unsafe_allow_html=True)
            if ogun_adi in OGUN_ORANLARI:
                st.toggle("Bu öğünü yedim", key=f"yedim_{ogun_adi}")

if plan:
    with sol:  # sol sütunun altı boş kalmasın diye tablo grafiklerin altına yerleşir
        st.write("")
        with st.expander("Optimizasyon tablosu (SciPy MILP): hedefe en yakın kombinasyon", icon="📊"):
            st.caption(f"Besin veritabanı: besinler.csv ({len(optimizer.besinleri_yukle())} Türk mutfağı besini, 100 g değerleri). "
                       "Her öğün için hedeften toplam yüzde sapmayı en aza indiren besin ve gramajlar seçildi.")
            for ogun_adi, tablo in plan.items():
                if tablo is None or tablo.empty:
                    st.markdown(f"**{ogun_adi}:** uygun besin bulunamadı (kısıtları gevşetmeyi dene).")
                    continue
                toplam = optimizer.tablo_toplami(tablo)
                sapma = optimizer.sapma_yuzdesi(toplam, ogun_hedefleri[ogun_adi])
                st.markdown(f"**{OGUN_IKON[ogun_adi]} {ogun_adi}** · toplam {toplam.kalori:.0f} kcal · sapma: "
                            + ", ".join(f"{ad} {v:+.1f}%" for ad, v in sapma.items()))
                st.dataframe(tablo, hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# Alt: AI Diyetisyen Asistanı (sohbet)
# ---------------------------------------------------------------------------
st.write("")
with st.container(key="kart_sohbet"):
    st.markdown('<div class="bolum-baslik">AI Diyetisyen Asistanı</div>'
                f'<div class="kart-alt">Kalan bakiyen: {kalan.kalori:.0f} kcal · {kalan.protein_g:.0f} g protein · '
                f'{kalan.karb_g:.0f} g karbonhidrat · {kalan.yag_g:.0f} g yağ</div>',
                unsafe_allow_html=True)

    gecmis_alani = st.container(height=360 if st.session_state.mesajlar else "content")

    # Hazır sorular: buton etiketi kısa, gönderilen soru tam cümle
    hazir_sorular = {"🍽️ Akşam dışarıda yiyeceğim": "Akşam dışarıda yiyeceğim, öğle yemeğini nasıl dengelemeliyim?",
                     "🌙 Kalanıma uygun akşam yemeği": "Kalan makrolarıma uygun bir akşam yemeği öner.",
                     "🏋️ Antrenman sonrası ne yemeli?": "Antrenmandan sonra ne yemeliyim?"}
    secilen_soru = None
    for sutun, (etiket, soru_metni) in zip(st.columns(len(hazir_sorular)), hazir_sorular.items()):
        if sutun.button(etiket, width="stretch", help=soru_metni):
            secilen_soru = soru_metni

    soru = st.chat_input("Diyetisyenine bir soru sor...") or secilen_soru
    if soru:
        st.session_state.mesajlar.append({"rol": "user", "icerik": soru})
        profil_metni = (f"{profil.yas} yaş, {profil.cinsiyet}, {profil.boy_cm:g} cm, {profil.kilo_kg:g} kg, "
                        f"aktivite: {profil.aktivite}, hedef: {profil.hedef}, "
                        f"diyet/alerji: {', '.join(kisitlamalar) or 'yok'}, "
                        f"sevmedikleri: {', '.join(sevilmeyenler) or 'yok'}")
        baglam = ai_coach.sohbet_baglami(profil_metni, gunluk, yenen, kalan, menu)
        with gecmis_alani:
            with st.spinner("Düşünüyor..."):
                cevap, hata = ai_coach.sohbet_cevapla(api_key, st.session_state.mesajlar, baglam,
                                                      kalan, kisitlamalar, sevilmeyenler)
        if hata:
            cevap += f"\n\n_{hata}_"
        st.session_state.mesajlar.append({"rol": "assistant", "icerik": cevap})

    with gecmis_alani:
        if not st.session_state.mesajlar:
            with st.chat_message("assistant", avatar="🌿"):
                st.markdown("Merhaba! Hedeflerini ve bugün yediklerini biliyorum. "
                            "Öğün, porsiyon ya da tarif hakkında ne istersen sorabilirsin.")
        for mesaj in st.session_state.mesajlar:
            avatar = "🌿" if mesaj["rol"] == "assistant" else "🙂"
            with st.chat_message(mesaj["rol"], avatar=avatar):
                st.markdown(mesaj["icerik"])

    if st.session_state.mesajlar and st.button("Sohbeti temizle"):
        st.session_state.mesajlar = []
        st.rerun()

# ---------------------------------------------------------------------------
# En alt: tıbbi sorumluluk reddi
# ---------------------------------------------------------------------------
st.markdown("""
<div class="uyari"><div class="uyari-ikon">🌾</div><div>
  <b>Önemli uyarı:</b> Bu uygulama tıbbi tavsiye niteliği taşımaz, bilgilendirme ve planlama amaçlıdır.
  Hesaplamalar genel formüllere dayanır ve kişisel farklılıkları tam yansıtmaz. Kronik hastalık, gebelik,
  emzirme, yeme bozukluğu ya da ilaç kullanımı gibi durumlarda beslenme planını mutlaka bir hekim veya
  diyetisyenle birlikte yap.
</div></div>
<div class="alt-yazi">AI Diyetisyen · Görsel Programlama I · Aykan Sanal · 2026</div>
""", unsafe_allow_html=True)
