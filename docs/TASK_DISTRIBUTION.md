# Görev Dağılımı

## Genel prensip

- Her görev tek bir kişiye atanır, diğer kişi gözden geçirir (PR review).
- Her iki kişi de her hafta en az birkaç anlamlı commit atar.
- Branch isimleri: `feat/emre-<konu>`, `feat/sila-<konu>`

## Hafta 1: Diyagramlar

| Görev | Sorumlu | Gözden geçiren | Branch |
|-------|---------|----------------|--------|
| Use case diyagramı | Emre | Sıla | `feat/emre-usecase` |
| Sistem mimarisi diyagramı | Emre | Sıla | `feat/emre-architecture` |
| Akış 1: Uçtan uca sorgu → brifing (ReAct + durma ölçütü) | Sıla | Emre | `feat/sila-flows` |
| Akış 2: Web tarama ve içerik çekme (bot engeli, fallback) | Sıla | Emre | `feat/sila-flows` |
| Akış 3: Varlık-ilişki çıkarımı ve Neo4j'ye yazma | Emre | Sıla | `feat/emre-flows` |
| Akış 4 (bonus): Atıf doğrulama | Sıla | Emre | `feat/sila-flows` |
| AI pipeline diyagramı | Sıla | Emre | `feat/sila-pipeline` |
| GitHub Issues: REQ-01, 02, 03 | Emre | Sıla | - |
| GitHub Issues: REQ-04, 05, 06 | Sıla | Emre | - |

## Hafta 2: Mockup + Veritabanı

| Görev | Sorumlu | Gözden geçiren |
|-------|---------|----------------|
| Figma prototipi (en az 6 ekran), [issue #14](https://github.com/eemreus/Multi-Agent-ve-GraphRAG-Tabanl-Otonom-Finansal-stihbarat-Platformu/issues/14) | Emre | Sıla |
| ER diyagramı (PostgreSQL) | Emre | Sıla |
| Neo4j graf şeması | Emre | Sıla |
| Veri sözlüğü | Emre + Sıla | Karşılıklı |
| Teknoloji yığını tablosu | Emre + Sıla | Karşılıklı |
| 5 dk sunum hazırlığı | Emre + Sıla | - |

## Hafta 3: Veri + AI Baseline (Demo)

Ayrıntı: [10-hafta3-plan.md](10-hafta3-plan.md)

| Görev | Sorumlu | Gözden geçiren |
|-------|---------|----------------|
| Veri toplama hattı (#18) | Sıla | Emre |
| Dondurulmuş test seti ve etiketleme (#19) | Sıla, etiket Emre + Sıla | Karşılıklı |
| EDA notebook'u (#20) | Emre | Sıla |
| Neo4j ve varlık-ilişki çıkarımı (#21) | Emre | Sıla |
| GraphRAG baseline (#22) | Emre | Sıla |
| Vektör RAG baseline (#23) | Sıla | Emre |
| Ölçüm ve hedef tablosu (#24) | Emre | Sıla |
| Açık teknoloji kararları (#25) | Sıla | Emre |
| 5 dk demo sunumu (#26) | Emre + Sıla | - |

## Genel not

Bu dağılım bir başlangıç önerisidir, isterseniz değiştirilebilir. Önemli olan haftalar boyunca yükün dengeli kalması ve her iki kişinin commit geçmişinin repoda görünmesidir.

## Hafta 5: Frontend + Ara Demo

| Görev | Sorumlu | Gözden geçiren |
|-------|---------|----------------|
| Figma arayüzünü gerçek sisteme göre güncelleme ([09-mockup.md](09-mockup.md)) | Emre | Sıla |
| Frontend: giriş, geçmiş (CRUD), yeni soru, cevap, graf, deneyler, sistem (`frontend/`) | Emre | Sıla |
| Backend uçları ve `research_sessions` geçmiş alanları (`0002` migration) | Emre | Sıla |
| 3 yapay zeka deneyi: GraphRAG/vektör RAG, graf derinliği 1–3, önbellek kapalı/açık (`src/olcum/deneyler.py`) | Emre (kod), Sıla (ölçümü kendi bilgisayarında çalıştırır) | Karşılıklı |
| Canlı ara demo akışı ([14-demo-akisi.md](14-demo-akisi.md)) | Emre + Sıla | Karşılıklı |

## Hafta 6: AI Entegrasyonu

| Görev | Sorumlu | Not |
|-------|---------|-----|
| Model servis olarak bağlı, hazırlık denetimi (`/hazir`, Sistem sayfası) | Emre | [15-ai-entegrasyonu.md](15-ai-entegrasyonu.md) |
| Girdi/çıktı doğrulama, sebebe göre hata yönetimi (503/504/502), zaman aşımı | Emre | `src/hatalar.py`, `tests/test_hata_yonetimi.py` |
| Sonuçlar veritabanında (`research_sessions`, `agent_logs.error_code` sebep kodu) | Emre | `0002` migration + telemetri |
| Hata analizi (`python -m src.olcum.hata_analizi`) ve hibrit erişim kodu | Emre | Belge bölüm 4 |
| Hibrit erişim ölçümü (yapıldı, F1 artmadı) ve Deney 2-3 ölçümü (GPU gerekir) | Sıla | Komutlar belge bölüm 4'te; sonuç dosyalarını commit eder |

