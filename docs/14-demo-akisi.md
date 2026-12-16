# Hafta 3 demo akışı (#26, 5 dakika)

Slaytlar: `docs/sunum/ParaGoz-Hafta3-Demo.pptx` ve `.pdf` (10 slayt; son slayt yedek). Konuşma notları PPTX'in not bölümünde.

## Önceden hazırlık (demodan en az 15 dakika önce, Sıla'nın RTX 4060'lı bilgisayarında)

1. Docker Desktop açık, Ollama uygulaması açık olsun.
2. `docker compose up -d`, sonra tarayıcıda http://localhost:7474 (kullanıcı `neo4j`, parola `paragoz-dev-sifre`). Graf dolu olmalı: `MATCH (n) RETURN labels(n)[0] AS tur, count(*) AS adet` sorgusu 5 tür göstermeli.
3. Terminalde proje klasöründe sanal ortamı etkinleştir (`.venv\Scripts\Activate.ps1`) ve `$env:PYTHONUTF8 = "1"` yaz.
4. **Isınma:** demo sorusunu bir kez çalıştır (aşağıda). İlk çağrı modeli belleğe yükler ve yavaştır; sınıfta ikinci çağrı daha hızlı olur.
5. Terminal yazı boyutunu büyüt, ikinci ekran/sunum yanında hazır dursun.

## Dakika dakika

| Süre | Ne gösterilir | Kim | Ne söylenir |
|---|---|---|---|
| 0:00–0:30 | Slayt 1–2 | Emre | Projeyi ve üç hedefi (F1 +%20, uydurma atıf <%5, p95 <2,5 sn) söyle |
| 0:30–1:15 | Slayt 3–4 | Sıla | Sistem akışı ve dondurulmuş test seti (40 sayfa, 40 soru) |
| 1:15–2:00 | Slayt 5–6 | Emre | 0,035 → 0,443; vektör RAG 0,509; üç hedeften biri karşılandı. Dürüstçe söyle |
| 2:00–3:30 | **Canlı demo** (slayt 9) | Sıla yazar, Emre anlatır | Aşağıdaki iki soru |
| 3:30–4:15 | Slayt 7 | Emre | Bulgu: graf bir dizin olarak işe yarıyor, doğru sayfaya ulaşmak darboğaz |
| 4:15–5:00 | Slayt 8 | Sıla | Hafta 4 planı; sorulara hazır ol (slayt 10 yedek) |

## Canlı demo adımları

**Adım 1: Graf (yaklaşık 30 sn).** Neo4j Browser'da:

```cypher
MATCH (a)-[r]->(b) RETURN a,r,b LIMIT 50
```

Söyle: "Düğümler şirket, kişi, olay; her kenarın kaynak sayfası ve kanıt cümlesi var."

**Adım 2: Soru 1, iki adım (yaklaşık 30 sn bekleme).**

```powershell
python -m src.graphrag.sor --no K10
```

Soru: *Sabancı Holding Stratejik Yatırımlar Başkanı Murat Pınar daha önce hangi şirketin CEO'suydu ve bu şirketin faaliyet sektörü hangisidir?* Beklenen cevap: Enerjisa Enerji; enerji. Bu soruda GraphRAG vektör RAG'den iyi çıktı (F1 0,60 ve 0,36) ve atıfta doğru sayfa var.

**Adım 3: Soru 2, tek adım.**

```powershell
python -m src.graphrag.sor --no S03
```

Soru: *THY'nin Air Europa'ya dönüştürülebilir borç olarak yatıracağı tutar nedir?* Beklenen cevap: 300 milyon Euro (355 milyon dolar). Ölçümde bu soru GraphRAG'de 0,67, vektör RAG'de 1,0 aldı; kısmi puan beklenir, dürüstçe söyle.

**Adım 4: Atıfı göster.** Çıktıdaki ATIFLAR bölümünde alıntının kaynak sayfa künyesini göster ve "atıf sayfa metninde doğrulanıyor, bu yüzden uydurma atıf %0" de.

## Yedek planlar

- **Model cevap vermezse ya da çok yavaşsa** (soru başına 15–30 sn normaldir, ilk çağrı daha uzun): beklerken Adım 1'i anlat. 60 sn'yi geçerse durdur (Ctrl+C) ve `results/puanlar.csv` dosyasını aç: soru bazında puanları göster.
- **Neo4j açılmazsa:** `docs/06-neo4j-graf-semasi.md` ve slayt 3'ü göster, canlı demo yapılamadığını söyle.
- **Sunum bilgisayarı başka ise:** demo yalnızca Sıla'nın bilgisayarında çalışır (GPU, Docker, Ollama orada). Ekranı paylaşmak ya da onun bilgisayarından sunmak gerekir.

## Beklenen sorular

- *Neden vektör RAG önde?* Sorular çoğunlukla rakam/tarih/tutar istiyor; bunlar grafa ilişki olarak girmiyor. Graf burada yalnızca hangi sayfalara bakılacağını belirliyor ve doğru sayfa atıflarda 14/40 soruda görünüyor. Hafta 4'te iki yöntemi birleştireceğiz.
- *Gecikme neden 27 sn?* Soru başına iki model çağrısı, yerel 8B model. Hedef bu kurulumla gerçekçi değildi; Hafta 4'te çağrı sayısını azaltmayı deneyeceğiz.
- *Test seti neden küçük?* 40 sayfa, 40 soru; Hafta 3 için baseline. Sonuçlar bu boyutta kaba ölçümdür.

---

# Hafta 5 ara demo akışı (arayüz üzerinden, 5 dakika)

Hafta 3'teki komut satırı demosunun yerine tarayıcıdaki arayüz kullanılır. Hazırlık Sıla'nın bilgisayarında:

1. `docker compose up -d --build` (Neo4j, PostgreSQL, Redis, gateway, ajanlar), Ollama açık.
2. İlk kez: `alembic upgrade head` (0002 geçmiş alanlarını ekler).
3. `cd frontend`, ilk kez `npm install`, sonra `npm run dev` ve http://localhost:5173. API anahtarı `.env` içindeki `API_KEYS` değeri (varsayılan `gelistirme-anahtari`).
4. **Isınma:** "Yeni soru" ekranından bir soruyu bir kez çalıştır, ilk çağrı modeli belleğe yükler.
5. Deney tabloları için bir kez `python -m src.olcum.deneyler --sinir 10` (yaklaşık 15–25 dk). Çıktıdan sonra `results/deneyler.json` oluşur ve "AI deneyleri" ekranı dolar.

| Süre | Ekran | Ne yapılır |
|---|---|---|
| 0:00–0:30 | Giriş | API anahtarıyla gir. Her kullanıcının geçmişi yalnızca kendisine görünür. |
| 0:30–2:00 | Yeni soru → Cevap | **Create:** örnek soruyu seç, "GraphRAG" ile cevapla. Güven mührünü ve atıf alıntısını göster, "kaynakta doğrulanamayan alıntı cevaptan elenir" de. |
| 2:00–2:45 | Cevap | **Update:** adı değiştir, not yaz ve kaydet. |
| 2:45–3:15 | Araştırmalarım | **Read:** listede kaydı bul, arama kutusunu göster. Sayfayı yenile, kayıt PostgreSQL'den geri gelir. |
| 3:15–3:45 | Bilgi grafiği | Pegasus ara, bir ilişkiye tıkla: kanıt cümlesi ve kaynak sayfa görünür. |
| 3:45–4:30 | AI deneyleri | GraphRAG ve vektör RAG tablosunu, derinlik ve önbellek deneylerini göster. Hedeflerin tamamı karşılanmadı, dürüstçe söyle. |
| 4:30–5:00 | Araştırmalarım | **Delete:** kaydı sil, onay penceresini göster. |

Yedek planlar:

- **Model yavaşsa:** bekleme ekranı geçen süreyi gösterir. 60 saniyeyi geçerse önceden kaydedilmiş bir araştırmayı "Araştırmalarım"dan aç ve cevap ekranını oradan anlat.
- **API'ye ulaşılamıyor hatası:** `docker compose ps` ile gateway'in ayakta olduğunu kontrol et, hata ekranında "Tekrar dene".
- **Beklenen sorular:** F1 hedefi neden karşılanmadı? (`docs/11-hafta3-olcum.md`: sorular rakam/tarih ağırlıklı, graf doğru sayfaya ulaşmayı sağlıyor ama cevabı vektör RAG daha iyi çıkarıyor.) Uydurma atıf nasıl %0? (atıf sayfa metninde doğrulanamazsa elenir.)

# Hafta 6 demo akışı (hocaya, 6–7 dakika)

Bu hafta eklenenler: model servis olarak bağlı ve sağlık kontrolü, girdi doğrulama ve hata kodları, sonuçlar veritabanında,
hata analizi, **grafikli deney ekranı**. Hazırlık yukarıdaki Hafta 5 listesiyle aynıdır, ek olarak `git pull` ve
`results/` içindeki dosyaların güncel olması gerekir.

| Süre | Ekran | Ne söylenir / gösterilir |
|---|---|---|
| 0:00–0:45 | Sistem ve ölçüm | "Bileşenler" kartı: Ollama, Neo4j, hibrit erişim durumu. Model ayrı bir servis, arayüz onun durumunu canlı gösteriyor. Hedef tablosu: uydurma atıf %0 (hedef <%5), F1 farkı −%13 (hedef ≥ +%20, **karşılanmadı**), p95 ≈ 17 sn (hedef <2,5 sn, **karşılanmadı**). |
| 0:45–2:15 | Yeni soru | Pegasus sorusu: %52,81, "Yüksek" güven mührü, atıf alıntısı. Alıntı kaynak sayfada birebir geçmiyorsa cevaptan elenir. |
| 2:15–3:00 | Hata yönetimi (isteğe bağlı canlı) | `docker stop paragoz-graphrag-agent`, soru sor: arayüz "ajan servisine ulaşılamadı" der, hata kodu 502 ve açıklama görünür; `docker start paragoz-graphrag-agent`. Boş soru ve çok uzun soru 422 döner. |
| 3:00–3:45 | Araştırmalarım | Cevaplar PostgreSQL'e kaydedilir (CRUD). Sayfa yenilenince kayıt geri gelir. |
| 3:45–4:45 | Bilgi grafiği | Düğüm = şirket/kişi/kuruluş, kenar = ilişki, kenara tıklayınca kanıt cümlesi. Derinlik = "kaç adım komşuluğa bak". Grafın büyüklüğünü söyle (tam korpus işlenmişse kaç düğüm olduğunu ekrandan oku). |
| 4:45–6:30 | AI deneyleri | Yukarıdan aşağı grafikler: Deney 1 (türe göre F1: vektör RAG her türde önde), Deney 2 (derinlik 1 → 2 F1 0,57 → 0,67; 3 aynı), Deney 3 (önbellek: 9,9 sn → 1,4 sn, model çağrısı 10 → 2), **Hata analizi**: 40 sorunun 14'ünde doğru sayfaya hiç ulaşılamadı, vektör RAG 37/40, GraphRAG 14/40. Sonuç: darboğaz cevap üretimi değil **erişim**. |
| 6:30–7:00 | Kapanış | Dürüst özet: uydurma atıf hedefi tutuyor, F1 ve gecikme hedefleri tutmuyor, sebebi ölçüldü. Sıradaki iş: gömme tabanlı pasaj seçimi (`GRAPHRAG_PASAJ=gomme`) ve tam korpusla graf. |

Beklenen sorular:

- **"Bu grafik pasta grafiği mi?"** Hayır: gruplu çubuk grafik. Bağımlılık eklemeden elle SVG olarak çiziyoruz (`frontend/src/bilesenler/Grafik.tsx`). Cevapların dağılımı için pasta yerine yığılmış yatay çubuk kullandık, çünkü parçaların sayısı okunaklı kalıyor.
- **"Neden F1 hedefi tutmadı?"** Hata analizi: yanlışların çoğu (14/40) doğru sayfaya ulaşılamadığından. (Düzeltme: sonraki erişim ölçümü doğru sayfanın pasajlarda 39/40 soruda bulunduğunu gösterdi; kayıp cevap üretiminde.) Eski not: Yerel 8B model ve anahtar sözcüklü pasaj seçimi darboğaz. Bunu `python -m src.olcum.erisim` ile cevap üretmeden de ölçüyoruz.
- **"Hibrit denediniz mi?"** Evet, F1 0,425 ile daha kötü çıktı (docs/15), bu yüzden kapalı; ölçümü olumsuz sonuç olarak raporladık.
