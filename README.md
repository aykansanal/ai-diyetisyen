# AI Diyetisyen: Kişiselleştirilmiş Beslenme ve Makro Planlayıcı

![Python](https://img.shields.io/badge/Python-3.11%2B-2F5D46?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.46%2B-D9774B?logo=streamlit&logoColor=white)
![SciPy](https://img.shields.io/badge/SciPy-MILP-7E9A3B?logo=scipy&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-3.8%20Flash-E3A72F?logo=googlegemini&logoColor=white)

Kullanıcının profilinden günlük kalori ve makro hedeflerini bilimsel formüllerle hesaplayan, Türk mutfağı besinlerinden bu hedeflere en yakın menüyü doğrusal programlama ile bulan ve Gemini API ile kişisel menü ve beslenme sohbeti sunan Streamlit uygulaması.
Görsel Programlama dersi proje ödevi.

**Geliştiren:** Aykan Sanal · Balıkesir Üniversitesi Balıkesir Meslek Yüksekokulu, Bilgisayar Programcılığı

![Ana ekran](docs/ekran/1-ana-ekran.png)

> **English summary.** A Streamlit nutrition planner for Turkish cuisine. It computes BMR (Mifflin-St Jeor), TDEE and macro targets, then solves a **mixed-integer linear program (SciPy `milp`)** over a 107-item food database to build each meal as close to its targets as possible (typically within 1–5%). **Gemini 3.8 Flash** returns the daily menu as schema-validated JSON and powers a chat assistant that knows the user's remaining macros. If no API key is set or the request fails, the app falls back to the optimizer's menu and a rule-based assistant, so it never breaks.

## Öne çıkanlar

- **Hesaplama yapay zekâya bırakılmıyor:** kalori ve makrolar Python'da formülle hesaplanıyor, yapay zekâya kesin kısıt olarak veriliyor.
- **Matematiksel optimizasyon:** her öğün, hedeften yüzde sapmayı en aza indiren karışık tamsayılı doğrusal programla seçiliyor; porsiyon sınırları, çeşitlilik, alerji ve sevilmeyen yiyecek kısıtlarıyla.
- **Yapılandırılmış çıktı:** Gemini menüyü Pydantic şemasına uyan JSON olarak döndürüyor, arayüz bunu doğrudan kartlara bölüyor.
- **Çökmeyen tasarım:** anahtar yoksa ya da API hata verirse menü optimizasyondan, sohbet kurallı cevaplardan geliyor.
- **Canlı takip:** yenen öğün işaretlenince halka göstergeler ve sohbetin bildiği kalan bakiye güncelleniyor.

| Grafikler ve günlük menü | Kalan makroları bilen asistan |
|---|---|
| ![Grafikler ve menü](docs/ekran/2-grafikler-ve-menu.png) | ![Sohbet asistanı](docs/ekran/3-sohbet-asistani.png) |

| Katman | Araç |
|---|---|
| Programlama dili | Python 3.11+ |
| Arayüz | Streamlit + özel CSS, "Taze & Doğal" tema (krem, orman yeşili, adaçayı, bal, kiremit; Fraunces + Outfit yazı tipleri) |
| Hesaplama | Pandas, NumPy (Mifflin-St Jeor, TDEE, makro dağılımı, 12 haftalık projeksiyon) |
| Optimizasyon | SciPy `milp` (karışık tamsayılı doğrusal programlama, HiGHS çözücü) |
| Görselleştirme | Plotly (makro donut grafiği, kilo projeksiyonu) |
| Yapay zekâ | `google-genai` SDK, `gemini-3.8-flash` (JSON yapılandırılmış çıktı; model kaldırılmışsa ya da o an yoğunsa sıradaki Flash modeline geçilir, istekler zaman aşımıyla sınırlıdır) |

## Hızlı başlangıç (Windows)

Bilgisayarda Python 3.11 veya üstü kurulu olmalı (yoksa: `winget install Python.Python.3.12`).
Proje klasöründeki **`calistir.bat`** dosyasına çift tıkla. İlk çalıştırmada Python ortamını kurup paketleri indirir (birkaç dakika, internet gerekir), sonra uygulamayı tarayıcıda açar. Sonraki açılışlar birkaç saniye sürer.

## Elle kurulum

Proje klasöründe PowerShell aç:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Gemini API anahtarı (isteğe bağlı)

Anahtar olmadan da uygulama tam çalışır: menü doğrusal programlama ile hesaplanır, sohbet kurallı cevap verir.
Yapay zekâ menüsü ve serbest sohbet için [Google AI Studio](https://aistudio.google.com/apikey) üzerinden ücretsiz bir anahtar al ve iki yoldan birini kullan:

- Uygulamanın sol panelindeki **Gemini API anahtarı** kutusuna yapıştır, ya da
- Ortam değişkeni olarak tanımla (kalıcı): `setx GEMINI_API_KEY "anahtarın"` ve yeni bir PowerShell aç.

## Çalıştırma

```powershell
.venv\Scripts\python.exe -m streamlit run app.py
```

ya da `calistir.bat` dosyasına çift tıkla. Tarayıcıda `http://localhost:8501` açılır.

Hesaplama motoru ve optimizasyon komut satırından da denenebilir:

```powershell
.venv\Scripts\python.exe calculator.py
.venv\Scripts\python.exe optimizer.py
```

## Dosyalar

| Dosya | Görevi |
|---|---|
| `app.py` | Streamlit arayüzü, özel CSS, kullanıcı etkileşimi |
| `calculator.py` | BMR, TDEE, hedef kalori, makro dağılımı, öğünlere bölme, 12 haftalık kilo projeksiyonu |
| `optimizer.py` | Besin veritabanından hedef makrolara en yakın kombinasyonu seçen MILP modeli |
| `ai_coach.py` | Gemini ile JSON menü üretimi, sohbet asistanı, güvenli yedek mekanizması |
| `besinler.csv` | 107 Türk mutfağı besini, 100 g başına kalori ve makro değerleri |
| `.streamlit/config.toml` | Tema: renkler, yazı tipleri, köşe yarıçapları |
| `docs/ekran/` | README ekran görüntüleri |

## Ekran yerleşimi

- **Sol panel:** yaş, cinsiyet, boy, kilo, aktivite düzeyi, hedef (kilo verme / koruma / kas kazanımı), diyet ve alerjiler, sevilmeyen yiyecekler, Gemini API anahtarı, VKİ.
- **Üst:** günlük hedef kalori, protein, karbonhidrat ve yağ kartları. İlerleme çubukları "yedim" olarak işaretlenen öğünlere göre dolar.
- **Orta sol:** makro dağılımı donut grafiği, 12 haftalık tahmini kilo grafiği, optimizasyon tablosu.
- **Orta sağ:** kahvaltı, öğle, akşam ve ara öğün kartları.
- **Alt:** kalan makro bakiyesini bilen sohbet asistanı (`st.chat_message`).
- **En alt:** tıbbi sorumluluk reddi.

## Hesaplama yöntemi

1. **BMR (Mifflin-St Jeor):** Erkek `10·kilo + 6,25·boy − 5·yaş + 5`, Kadın `10·kilo + 6,25·boy − 5·yaş − 161`.
2. **TDEE:** BMR × aktivite çarpanı (1,2 / 1,375 / 1,55 / 1,725 / 1,9).
3. **Hedef kalori:** kilo verme TDEE − 500, koruma TDEE, kas kazanımı TDEE + 300. Güvenli alt sınır: kadın 1200, erkek 1500 kcal.
4. **Makrolar:** protein kilo verme 2,0 / koruma 1,6 / kas 1,8 g/kg (VKİ 25 üstünde VKİ 25'e karşılık gelen kilo kullanılır), yağ kalorinin %25–30'u, karbonhidrat kalan kaloriden.
5. **Öğün dağılımı:** kahvaltı %25, öğle %35, akşam %30, ara öğün %10.
6. **Projeksiyon:** 7700 kcal ≈ 1 kg kuralı. TDEE her hafta yeni kiloyla yeniden hesaplanır; sabit açıklı basit hesap da grafikte kesikli çizgiyle gösterilir.

## Optimizasyon modeli

Her öğün için ayrı bir karışık tamsayılı doğrusal program çözülür:

- **Değişkenler:** her besinin miktarı (sürekli), menüde olup olmadığı (0/1), dört besin öğesi için hedefin üstünde ve altında kalan sapma.
- **Amaç:** kalori, protein, karbonhidrat ve yağın hedeften yüzde sapmalarının ağırlıklı toplamını en aza indirmek.
- **Kısıtlar:** seçilen besin gerçekçi porsiyon aralığında olur; öğün başına çeşit sayısı sınırlıdır; aynı gruptan (ör. iki ekmek) tek besin seçilir; öğle ve akşamda en az bir ana yemek bulunur; bir öğünde kullanılan besin diğer öğünlerde tekrar edilmez; diyet, alerji ve sevilmeyen yiyecekler aday listesinden çıkarılır.

## Yapay zekâ ve yedek mekanizma

- Python'ın hesapladığı öğün hedefleri, kısıtlar ve optimizasyonun bulduğu referans kombinasyon prompt'a gömülür; Gemini menüyü şemaya uygun JSON olarak döndürür ve arayüz bunu kartlara böler.
- Anahtar yoksa ya da istek başarısız olursa uygulama çökmez: menü optimizasyon sonucundan, o da yoksa sabit demo menüden gelir; sohbet kalan bakiyeye göre kurallı cevap verir.

> Besin değerleri genel besin bileşim tablolarından alınmış yaklaşık değerlerdir. Bu uygulama tıbbi tavsiye niteliği taşımaz, bilgilendirme ve planlama amaçlıdır.
