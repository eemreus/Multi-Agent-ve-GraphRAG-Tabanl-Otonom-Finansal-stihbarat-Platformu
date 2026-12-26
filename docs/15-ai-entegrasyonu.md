# Hafta 6: AI Entegrasyonu

Çizelgedeki teslim: model servis olarak bağlı, girdi doğrulama ve hata yönetimi, sonuçlar veritabanında, hata analizi.
Bu belge dört maddeyi tek yerde toplar. Kod: `src/hatalar.py`, `src/graphrag/pipeline.py`, `src/agent/main.py`, `src/api/`.
Testler: `tests/test_hata_yonetimi.py` (`python -m pytest`).

## 1. Model servis olarak bağlı

```
Tarayıcı ─► gateway :8000 ─► graphrag-agent :8001 ─► Ollama (llama3.1:8b, bge-m3)   [bilgisayarda, GPU]
              │  X-API-Key         │  X-Internal-Token  └► Neo4j :7687
              └► PostgreSQL, Redis
```

- Model, ajan servisinin arkasında ayrı bir süreçtir (Ollama). Ajan, Ollama'ya `OLLAMA_URL` ile bağlanır; Docker'dan
  bilgisayardaki Ollama'ya `host.docker.internal:11434` ile ulaşılır ve Ollama `OLLAMA_HOST=0.0.0.0` ile dinlemelidir
  ([13-calistirma-rehberi.md](13-calistirma-rehberi.md)).
- Modeli değiştirmek kod değişikliği istemez: `OLLAMA_MODEL`. Model adı önbellek anahtarına girer, eski cevaplar karışmaz.
- **Hazırlık denetimi:** `GET /hazir` (ajan, iç anahtarla) ve `GET /sistem` (gateway, `bilesenler` alanı) Ollama'ya
  ulaşılıyor mu, model yüklü mü, Neo4j açık mı söyler. Arayüzde **Sistem** sayfasının "Bileşenler" bölümünde görünür.
  Her denetimin süre sınırı 3 sn'dir, kapalı servis sayfayı bekletmez.

## 2. Girdi doğrulama ve hata yönetimi

### Girdi (kullanıcıdan gelen)

| Girdi | Kural | Yanıt |
|---|---|---|
| `soru` | Boşluklar sadeleştirilir, 3-500 karakter, metin olmalı | 422 |
| `derinlik` | 1, 2 ya da 3 (grafta çok adımlı gezinti sınırı, REQ-05) | 422 |
| `yontem` | `graphrag` ya da `vektor` | 422 |
| Başlık / not | Uzunluk sınırı, boş metin alanı temizler | 422 |
| `X-API-Key` | Geçerli anahtar, dakikada istek sınırı | 401 / 429 |
| Cypher | Derinlik tamsayıya çevrilip 1-3'e sıkıştırılır, kullanıcı metni sorguya yazılmaz (parametre) | |

Doğrulama iki katmandadır: gateway (Pydantic + `soru_temizle`) ve ajan servisi (aynı sınırlar). Ajan yalnızca gateway'den
gelir ama kendi girdisini de doğrular.

### Model çıktısı (modelden gelen)

Yerel 8B model bazen bozuk ya da beklenmeyen JSON üretir. `cikti_ayikla` ve `varlik_ayikla` bunu doğrular:

| Model ne döndürdü | Sonuç |
|---|---|
| Bozuk JSON, boş metin, `None` | "Kanıt yok" |
| JSON dizisi / sayı / metin (sözlük değil) | "Kanıt yok" (eskiden `AttributeError` ile 500 veriyordu) |
| `cevap` sayı | Metne çevrilir |
| `cevap` boş / sözlük | "Kanıt yok" |
| `atiflar` liste değil ya da öğeleri sözlük değil | O öğeler atılır |
| Atıf kaynak sayfada birebir yok | Atılır, `atilan_atif` sayılır (uydurma atıf %0) |

Önemli ayrım: **modelin kötü çıktısı** "Kanıt yok"a düşer, ama **model servisine ulaşılamaması** "Kanıt yok" olmaz. Hata
yukarı fırlar ve kullanıcıya gerçek sebep söylenir (Hafta 5'te Ollama kapalıyken 0,8 sn'de "Kanıt yok" dönmesi bu ayrımın
eksikliğinden olmuştu).

### Hata sebepleri (`src/hatalar.py`)

| Kod | HTTP | Sebep | Kullanıcıya |
|---|---|---|---|
| `model_servisi_yok` | 503 | Ollama'ya bağlanılamadı | Ollama çalışıyor mu? |
| `model_zaman_asimi` | 504 | Ollama süre içinde cevap vermedi (`OLLAMA_TIMEOUT_SN`, varsayılan 120 sn) | Biraz bekleyip tekrar dene |
| `model_hatasi` | 502 | Ollama hata döndürdü (örn. model yüklü değil) | `ollama list` |
| `graf_veritabani_yok` | 503 | Neo4j'ye bağlanılamadı | Neo4j çalışıyor mu? |
| `ajan_yok` | 502 | Gateway ajana ulaşamadı | Ajan servisi |
| `ajan_zaman_asimi` | 504 | Ajan 300 sn içinde cevap vermedi | Tekrar dene |
| `beklenmeyen_hata` | 500 | Diğer. Ayrıntı yalnızca sunucu loguna yazılır | Genel mesaj |

- Yanıttaki mesaj kullanıcıya güvenli sabit metindir; adres, parola gibi ham istisna metni dışarı çıkmaz (testlenir).
- Kod `X-Hata-Kodu` başlığında da gider. Arayüz mesajı olduğu gibi gösterir ve "Tekrar dene" sunar.
- Başarısız soru **geçmişe kaydedilmez** (araştırma listesinde "Kanıt yok" kirliliği yapmaz).
- `OLLAMA_TIMEOUT_SN` ölçümde görülen sınırsız beklemeyi (K16: 363 sn) keser.
- Değerlendirme betiği (`python -m src.graphrag.degerlendir`) tek sorudaki hatada durmaz; o soruyu `hata` alanıyla
  kaydeder ve sonuçta sayar.

## 3. Sonuçlar veritabanında

| Ne | Nerede | Not |
|---|---|---|
| Soru, cevap, atıflar, güven mührü, yöntem, derinlik, süre | `research_sessions` (`result` jsonb, `method`, `depth`, `latency_ms`) | `0002` migration |
| Kullanıcıya özel erişim | `research_sessions.user_id` (API anahtarının SHA-256 özeti) | Başkasının kaydı 404 |
| Her isteğin süresi, token sayısı, **hata sebebi** | `agent_logs` (`latency_ms`, `tokens_in/out`, `error_code`) | `error_code` artık sebep kodu (`model_servisi_yok` vb.) |
| Telemetri özeti (p50/p95, model isteği, önbellek isabeti, hata sayısı) | `GET /sistem` | p95 yalnızca hatasız model isteklerinden |

Ölçüm başarısız olursa istek bozulmaz (yazma hatası loglanır).

## 4. Hata analizi

Kaynak: `results/puanlar.csv`, `results/vektor-sonuc.json`, `data/test_seti/sorular.csv` (40 soru, 3. tur ölçümü).
Betik: `python -m src.olcum.hata_analizi` (model gerektirmez, aşağıdaki tablolar onun çıktısıdır).

### Hata grupları (GraphRAG, 40 soru)

| Grup | Soru | Pay |
|---|---|---|
| Doğru (F1 = 1) | 9 | %22 |
| Kısmen doğru (0,5 ≤ F1 < 1) | 6 | %15 |
| Yanlış, doğru sayfa atıfta yok (erişim sorunu) | 14 | %35 |
| Yanlış, doğru sayfa atıfta var (üretim sorunu) | 11 | %28 |

### Türe göre

| Tür | Soru | Doğru | Kısmen | Erişim sorunu | Üretim sorunu | GraphRAG F1 | Vektör F1 |
|---|---|---|---|---|---|---|---|
| tek | 10 | 7 | 1 | 0 | 2 | 0,824 | 0,967 |
| iki | 15 | 2 | 4 | 4 | 5 | 0,461 | 0,486 |
| uc | 10 | 0 | 1 | 5 | 4 | 0,196 | 0,232 |
| celiski | 5 | 0 | 0 | 5 | 0 | 0,123 | 0,219 |

### Doğru kaynak sayfaya ulaşma

| Ölçüt | Soru |
|---|---|
| Vektör RAG'in ilk 3 parçası doğru sayfayı içeriyor | 37/40 |
| GraphRAG'in atıflarında doğru sayfa var | 14/40 |
| Yalnızca vektör RAG doğru sayfaya ulaşmış | 23 |
| Yalnızca GraphRAG doğru sayfayı atfetmiş | 0 |
| GraphRAG'in erişim kaçaklarından vektörün bulduğu | 12/14 |

### Soru bazında karşılaştırma

| Sonuç | Soru |
|---|---|
| GraphRAG daha iyi (F1 farkı > 0,05) | 7 |
| Vektör RAG daha iyi | 15 |
| Eşit | 18 |

### Gecikme

Ortanca 16,6 sn.
60 sn'yi aşan sorular: K16 (363 sn). Bu tür sınırsız beklemeler artık `OLLAMA_TIMEOUT_SN` (varsayılan 120 sn) ile kesilir.

### Bulgular

1. **(Düzeltildi, bkz. bölüm 5) "Erişim sorunu" etiketi yanıltıcıydı.** 40 sorunun 14'ünde (%35) GraphRAG yanlış cevap veriyor ve doğru kaynak sayfa atıflarında yok.
   Ama "atıfta yok" ile "modele gitmedi" aynı şey değil: sonradan yapılan erişim ölçümü, doğru sayfanın pasajlarda 39/40
   soruda bulunduğunu gösterdi. Aşağıdaki yorumlar ilk hata analizinin yorumudur.
   Vektör RAG'in ilk 3 parçası doğru sayfayı 37/40 soruda içeriyor. Bu 14 sorunun 12'sinde vektör RAG doğru sayfaya
   ulaşmış. Yalnızca GraphRAG'in ulaştığı soru yok. Neden: grafa giren ilişkiler yalnızca küçük modelin sayfa başına
   çıkardığı yaklaşık 5 ilişkidir; aranan bilgi (rakam, tarih) çoğu zaman ilişki olarak grafta yok, doğru sayfa da aday
   listesine girmiyor.
2. **Üretim sorunu ikinci sırada.** 11 soruda (%28) doğru sayfa atıfta ama F1 < 0,5. Bu grup iki ve üç adımlı soruların
   çoğunu içeriyor (9/11): model birden fazla parçadan bilgi birleştirirken eksik ya da fazla sözcük üretiyor.
3. **Çelişki soruları (5/5) erişim grubunda.** Sistem kaynaklar arası çelişki tespiti yapmıyor (REQ-04 kısmen açık);
   bu türde F1 zaten en düşük (0,123).
4. **Cevap uzunluğu etkisi bu veriyle ölçülemiyor.** GraphRAG cevapları sonuç dosyasında saklanmamış (yalnızca puanlar);
   vektör RAG cevapları gold ile aynı uzunlukta (ortalama 7,7 sözcüğe karşı 7,1). Hipotez (uzun cümle F1'i düşürür)
   `degerlendir` çıktısı (`results/graphrag.json`) ile Sıla'nın bilgisayarında test edilebilir. Bu hipotez
   sonradan `src.olcum.cevap_analizi` ile test edilecek (bölüm 5).
5. **Gecikme uç değeri:** K16 363 sn sürmüş (diğerleri 4-27 sn). Sınırsız bekleme artık `OLLAMA_TIMEOUT_SN` ile kesiliyor.
6. **Sayı karşılaştırma uyarısı:** GraphRAG için "doğru sayfa" atıf düzeyinde, vektör RAG için ilk 3 parça düzeyinde
   ölçülür. Graf sayfayı bulup atıf yapmamış olabilir; yine de iki sayı arasındaki fark (14 ve 37) erişimin
   darboğaz olduğu sonucunu değiştirmeyecek kadar büyük.

### Denenen: hibrit erişim (ölçüldü, işe yaramadı)

Graftan gelen aday sayfalara vektör aramasının bulduğu sayfalar eklendi (`cevapla(..., ek_sayfalar=...)`, açma:
`GRAPHRAG_HIBRIT=1`). 15 Aralık'ta RTX 4060'lı bilgisayarda aynı 40 soruyla ölçüldü:

| Ölçüm | Hibrit kapalı | Hibrit açık | Vektör RAG |
|---|---|---|---|
| F1 | 0,443 | 0,425 | 0,509 |
| Uydurma atıf oranı | %0,0 | %21,9 (ölçüm hatası, aşağıda) | |
| p95 gecikme | 17,5 sn | 20,7 sn | |

**Sonuç: hibrit F1'i artırmadı (−0,018), gecikmeyi artırdı. Varsayılan kapalı kalıyor.**

- **%21,9 uydurma atıf gerçek değil, ölçüm hatasıydı.** Atıf denetimi `results/graphrag-hibrit.json` içindeki kaynak
  havuzuna bakıyor; havuza yalnızca test setinin 40 sayfası konmuştu. Hibrit, havuzdaki başka sayfalara atıf yapınca
  "kaynak kaydı yok" diye uydurma sayıldı. Hat içinde her atıf zaten kaynak sayfada birebir aranıyor, bulunamayan
  atılıyor. Düzeltme: `kaynak_metinleri()` artık `data/ham` altındaki tüm sayfaları yazıyor. Düzeltilmiş ölçüm henüz
  yapılmadı, bu yüzden hibrit için uydurma atıf sayısını kesin söyleyemiyoruz.
- **F1 neden artmadı (hipotez, ölçülmedi):** `pasaj_sec` aday sayfaları parçalayıp soruyla sözcük örtüşmesine göre
  yalnızca 6 parça seçiyor. Aday havuzu büyüyünce doğru sayfanın parçası bu sıralamada geride kalıyor olabilir; yani
  sayfa adaya girse bile modele ulaşmıyor. Erişim sorununun bir kısmı sayfa seçiminde değil, parça sıralamasında olabilir.
- **Çıkarım:** Hata analizindeki "vektör RAG 37/40, GraphRAG 14/40" farkı yalnızca aday sayfa eksikliği değil.
  Vektör RAG parçayı embedding benzerliğiyle sıralıyor, GraphRAG sözcük örtüşmesiyle.

Ölçüm komutları (tekrarlamak için): `python -m src.graphrag.degerlendir --hibrit`, ardından
`python -m src.olcum.run results/graphrag-hibrit.json results/vektor-sonuc.json`.

### Deney 2 ve 3 (15 Aralık, ilk 10 soru, llama3.1:8b, toplam 10,4 dk)

İlk 10 soru yalnızca tek ve iki adımlı sorulardan oluşuyor (S01-S10); üç adımlı ve çelişki soruları bu ölçümde yok.

| Deney 2: graf derinliği | F1 | Ortalama süre |
|---|---|---|
| 1 | 0,566 | 11,1 sn |
| 2 (varsayılan) | 0,666 | 10,3 sn |
| 3 | 0,666 | 9,8 sn |

Derinlik 1'den 2'ye çıkınca F1 0,10 artıyor, 2'den 3'e çıkınca artmıyor ve süre de artmıyor (10 soruda fark
gürültü sınırında). Varsayılan derinliğin 2 olması bu ölçümle uyumlu. Derinlik 3'ün faydası bu soru sayısıyla
söylenemez.

| Deney 3: önbellek (aynı 10 soru iki kez) | İkinci turda ortalama süre | İkinci turda model çağrısı |
|---|---|---|
| Kapalı | 9,87 sn | 10 |
| Açık | 1,42 sn | 2 |

Önbellek açıkken ikinci turda 8 soru önbellekten geldi. Model çağrısına giden 2 soru, atıfı doğrulanamadığı için
bilerek saklanmayan cevaplardı (yalnızca Yüksek ve Orta güvenli cevaplar saklanır). Önbellek, tekrarlanan soruda
gecikmeyi yaklaşık yedide birine indiriyor.

Uyarı: 10 soruluk örnek küçük, derinlik farkının gerçek olup olmadığı 40 soruyla (`--sinir 40`) doğrulanmalı.

### Sıradaki iyileştirmeler (etkisi büyükten küçüğe)

1. Parça sıralamasını embedding ile yapmak: `pasaj_sec` içindeki sözcük örtüşmesi yerine vektör indeksinin benzerliği
   (hibrit denemesinin gösterdiği olası darboğaz). Önce Sıla'nın bilgisayarında tek bayrakla denenebilir hale getirilir.
2. Üretim grubu: iki adımlı sorularda birden çok parçadan cevap birleştirme istemi, kısa değer formatı.
3. Çelişki tespiti (REQ-04): aynı varlık için kaynaklar farklı değer veriyorsa "Çelişkili" mührü.
4. Gecikme: varlık bulma çağrısını modelsiz yapmak (soru başına iki model çağrısından birini kaldırır).

## 5. Erişim ölçümü ve gömme tabanlı pasaj seçimi

İlk hata analizi darboğazın doğru pasaja ulaşmak olduğunu düşündürmüştü. Tam değerlendirme (40 soru × ~17 sn) yarım saat
sürdüğü için bunu hızlı denemek amacıyla cevap üreten modeli çağırmayan bir ölçüm eklendi:

```
python -m src.olcum.erisim --yaz results/erisim.json
```

Dört pasaj seçme stratejisini yan yana koyar: `anahtar_graf` (şimdiki yöntem), `gomme_graf` (graf aday sayfaları, gömme
benzerliğiyle), `gomme_birlesik` (graf + vektör sayfaları, gömme benzerliğiyle) ve `vektor_k4` (baseline). Ölçütler:
altın kaynak sayfa pasajlarda var mı (herhangi / hepsi) ve altın kanıt cümlesinin sözcüklerinin ne kadarı pasajlarda.

Gömme tabanlı seçim `GRAPHRAG_PASAJ=gomme` ile açılır (varsayılan `anahtar`), tam ölçüm için
`python -m src.graphrag.degerlendir --gomme` (sonuç `results/graphrag-gomme.json`). Ölçümde kazanç görülmeden açık hale
getirilmez; hibrit denemesinde olduğu gibi olumsuz sonuç da rapora yazılır.

## 6. Arayüzdeki grafikler

"AI deneyleri" ekranı tablolara ek olarak grafik gösterir: türe göre F1 (Deney 1), derinliğe göre F1 ve süre (Deney 2),
önbellekli ve önbelleksiz süre ve model çağrısı (Deney 3), cevapların dağılımı, doğru sayfaya ulaşma, soru bazında
kazanan ve 40 sorunun tek tek F1 değeri (hata analizi). Hata analizi verisi `python -m src.olcum.hata_analizi --json`
ile `results/hata-analizi.json` dosyasına yazılır; gateway yalnızca `./results` klasörünü gördüğü için arayüzün
ihtiyacı olan her şey bu dosyadadır.

### Erişim ölçümünün sonucu (Sıla'nın bilgisayarı, 40 soru)

| Strateji | Doğru sayfa pasajlarda (herhangi) | Doğru sayfaların hepsi pasajlarda | Kanıt sözcüğü oranı |
|---|---|---|---|
| anahtar_graf (şimdiki yöntem) | 39/40 | 25/40 | 0,886 |
| gomme_graf | 39/40 | 27/40 | 0,886 |
| gomme_birlesik (graf + vektör) | 38/40 | 19/40 | 0,882 |
| vektor_k4 (baseline) | 37/40 | 15/40 | 0,838 |

Bu tablo ilk teşhisi **çürütüyor**: modele giden pasajlarda doğru kanıt çoğu soruda var (GraphRAG yöntemi çok sayfalı
sorularda vektör RAG'den bile iyi: 25/40 karşısında 15/40), buna rağmen F1 0,443. Yani kayıp büyük ölçüde
**erişimde değil, cevap üretiminde ve biçiminde**. Önceki "14/40" sayısı, modelin doğru sayfayı atıf yapıp yapmadığını
ölçüyordu, sayfaya erişimi değil.

İki önemli uyarı:

1. **Bu üstünlüğün bir kısmı ölçüm düzeninden gelir.** Graf yalnızca 40 test sayfasından kuruldu; graf adayları hep bu
   40 sayfanın içinden çıkıyor. Vektör RAG ise 159 sayfalık korpusta arıyor. Karşılaştırma adil olsun diye graf 157
   sayfadan kurulup bu ölçüm tekrarlanmalı (`python -m src.graf.ingest --sirket hepsi`).
2. **Gömme tabanlı sıralamanın kazancı küçük** (25 → 27 sayfa-hepsi, kanıt oranı aynı); tek başına F1'i yükseltmesi
   beklenmez. Hibrit (graf + vektör sayfaları) kanıt oranını artırmadı, sayfa-hepsi'ni düşürdü (19/40): sayfa sayısı
   artınca 6 parça sınırı dolduruluyor.

Sıradaki ölçüm: `python -m src.olcum.cevap_analizi` (results/graphrag.json gerekir). Her soru için F1'in yanında
kesinlik, duyarlılık, cevap uzunluğu ve "Kanıt yok" sayısını verir; hangi cevabın "doğru ama uzun", hangisinin gerçekten
yanlış olduğunu ayırır.

### Cevap analizi: biçim kuralı (v5)

`results/cevap-analizi.csv` (40 soru) şunu gösterdi: kanıt pasajlarda bulunduğu 28 sorunun 16'sında GraphRAG F1 < 0,5.
Bunların bir kısmı biçimden geliyor. Tek değer istenen yerde tam cümle yazılıyor ("Pegasus'un sermayesinin yüzde 52,81'i
Esas Holding A.Ş.'ye aittir." F1 0,27; vektör RAG'in "52,81" cevabı 1,00). Çok parçalı sorularda yalnızca ilk parça veriliyor
("175", beklenen "175 uçak; 31 Mart 2026'da 129 uçak"). Bir kısmı ise gerçek üretim hatası (K13'te yanlış kişi, S09'da
yanlış unvan) ve "Kanıt yok" diyen 5 soru. Bunlardan S14, K15, K16, S20 gibi 4-5 soruda kanıt pasajlara hiç girmemiş.

`src/cevap_bicimi.py` ile iki sisteme AYNI cevap biçimi kuralı verildi (tek değer yaz, çok parçalıysa `;` ile ayır,
iki kaynak çelişiyorsa "Evet:" ile başla). Örnekler uydurma şirketlerden alınmıştır. Dikkat: kural bu 40 soruya bakılarak
yazıldı, bu yüzden ölçülen kazanç iyimser olabilir. Etkisi `degerlendir` ve vektör RAG yeniden çalıştırılarak ölçülür
(HAT_SURUMU 5, eski önbellek geçersiz).

### v5 sonucu (ortak biçim kuralı): vektör RAG yükseldi, GraphRAG yükselmedi

| | F1 | Ortalama kelime |
|---|---|---|
| Vektör RAG (v4 → v5) | 0,509 → **0,585** | 8,6 → 5,4 |
| GraphRAG (v4 → v5) | 0,443 → **0,444** | 6,9 → 4,1 |

F1 farkı −%13'ten **−%24**'e düştü (hedef ≥ +%20). Kural vektör RAG'e yaradı, GraphRAG'e yaramadı. GraphRAG'in yeni
cevaplarında kısalma var ama doğruluk artmadı: yanlış varlık ("Mustafa Özturan; Arçelik", "KUES", "Alex Cruz; THY"),
başka sorunun değeri ("49,12" cevabı %100 sorusuna) ve eskiden doğru olan S01'de "Kanıt yok". Yorum: GraphRAG istemi
vektör RAG'inkinden çok daha yüklü (pasajlar + graf ilişkileri + JSON biçimi + atıf kopyalama). 8B model bu yükte
ilişki satırlarındaki başka varlıklara kayıyor. Bu henüz kanıtlanmış değil, bir sonraki deney bunu ayırır.
p95 gecikme bu koşuda 36,6 sn (önceki 17,5 sn); sebep araştırılacak (GPU aynı anda başka işle meşgul olabilir).

### v6 sonucu: sade mod daha kötü (ablation, olumsuz sonuç)

`python -m src.graphrag.degerlendir --mod sade` ve `--mod sade_iliski` (düz vektör tarzı istem, atıf kaynaktan türetilir):

| Mod | İstem | F1 | Vektör RAG F1 | Uydurma atıf | p95 |
|---|---|---|---|---|---|
| json (şimdiki) | pasajlar + graf ilişkileri + JSON | 0,444 | 0,585 | %0 | 36,6 sn |
| sade | yalnızca graf seçimli pasajlar | 0,339 | 0,585 | %0 | 95,6 sn |
| sade_iliski | sade + graf ilişkileri | 0,328 | 0,585 | %0 | 87,2 sn |

"İstem fazla yüklü, sadeleştirince düzelir" hipotezi **çürüdü**: sadeleştirmek F1'i düşürdü. Sade modda atıf modelden
gelmez, kaynaktan türetilir (`atif_turet`); bu "model şuna dayandı" bilgisi değildir. Varsayılan mod `json` kalır.

Ölçüm koşulları: graf 40 test sayfasından kuruludur (250 düğüm: 112 şirket, 85 kişi, 28 yer, 17 olay, 8 ölçüt; 204 ilişki;
`data/cikarim` içinde 40 dosya). Tam korpus ingest'i (`--sirket hepsi`) henüz çalıştırılmadı. Gecikme koşudan koşuya
17 → 36 → 95 sn arasında değişti ve sebebi bilinmiyor (aynı anda çalışan başka bir süreç bulunmadı; makinede yalnızca
başka bir derse ait Jupyter çekirdeği vardı). Bu yüzden p95 sayıları güvenilir değildir; F1 gecikmeden bağımsızdır.

**Bu aşamadaki dürüst sonuç:** üç farklı istem tasarımı GraphRAG'i vektör RAG'in (0,585) altından çıkaramadı. Aynı model
ve aynı korpusla, bu test setinde graf bir doğruluk avantajı sağlamıyor; hedeflenen +%20 gerçekçi görünmüyor.

### Tam korpus grafı ile adil ölçüm (159 sayfa, 2009 varlık, 1021 ilişki)

Graf artık 159 sayfanın hepsinden kuruldu (ingest 14.290 sn). 40 sayfalık grafın arama havuzunu doğru sayfalara
kısıtlaması gibi bir avantaj kalmadı; erişim ölçümü şunu gösterdi:

| Strateji | Doğru sayfa (herhangi) | Doğru sayfaların hepsi | Kanıt oranı |
|---|---|---|---|
| anahtar_graf (şimdiki) | 39 → **23**/40 | 25 → **6**/40 | 0,886 → **0,760** |
| gomme_graf | 39 → 28 | 27 → 8 | 0,886 → 0,793 |
| gomme_birlesik (graf + vektör sayfaları, gömme sıralı) | 38 | 19 | 0,882 |
| vektor_k4 (baseline) | 37 | 15 | 0,838 |

Önceki "GraphRAG'in erişimi vektörden iyi" sonucu **ölçüm düzeninin yapaylığıydı** (40 sayfalık graf). Gerçek korpusta
graf tabanlı erişim vektör aramasından zayıf: 23/40 karşısında 37/40. Graf yalnızca vektör sayfalarıyla birleştirilip
gömme ile sıralanınca (`gomme_birlesik`) vektör RAG'den daha iyi erişim elde ediliyor (hepsi 19 karşısında 15, kanıt
oranı 0,882 karşısında 0,838).

Cevap F1'i: GraphRAG (json) **0,450**, vektör RAG **0,585** (fark −%23; hedef ≥ +%20 karşılanmadı). Uydurma atıf %0.
p95 gecikme bu koşuda 79 sn; sebebi hâlâ açıklanamadı (`cevap_analizi` artık gecikme dağılımını da verir).

### Hata bulundu: sade mod ve uygulamadaki vektör RAG cevabı JSON'a zorlanıyordu

GraphRAG'in model çağrısı (`ollama_generate`) Ollama'ya `format: json` ve `num_predict: 1500` gönderiyordu. İlişki çıkarma ve
JSON cevap için doğru, ama düz metin cevap isteyen iki yerde yanlıştı:

1. **Sade mod** (`--mod sade`): model düz cevap yerine JSON üretmeye zorlanıyor, cevap bozuluyor ve uzuyordu. Bu yüzden
   "sade" sonuçları (F1 0,26–0,34, p95 80–95 sn) **geçersizdir**; "sadeleştirmek zarar verir" sonucu çıkarılmamalı.
2. **Uygulamadaki vektör RAG** (arayüzde "Vektör RAG" yöntemi): aynı çağrıyı kullandığı için JSON'a zorlanıyordu. Ölçüm
   betiği (`src.rag.cli degerlendir`) kendi düz çağrısını kullandığından vektör F1 0,585 ölçümü doğrudur; ama uygulamadaki
   davranış ölçümden farklıydı.

Düzeltme: `ollama_generate_duz` (JSON zorlaması yok, `num_predict` 150); vektör RAG ve sade mod cevabı bunu kullanır,
ilişki çıkarma ve varlık bulma JSON modunda kalır. Sade modun ve hibrit sade modun yeniden ölçülmesi gerekir.
