# Hibrit motor (v2) ve otomatik deney

## Neden

Kayıtlı son ölçümde GraphRAG F1 0,443, vektör RAG 0,509 ve p95 27,4 sn idi (`results/puanlar.csv`). Kod incelemesinde görülen nedenler:

1. Soru başına iki model çağrısı (varlık bulma + cevap) ve modelin alıntıyı yeniden yazması.
2. Pasajların yalnızca graf aday sayfalarından, sözcük örtüşmesiyle seçilmesi: doğru sayfa 40 sorunun 14'ünde atıfa girmiş, vektör aramasında 37'sinde bulunmuş.
3. Sıfır kurulumda veritabanı tablolarının oluşmaması; çelişki denetiminin olmaması.

## Ne değişti

- **Arama:** tüm korpusta BM25 (Türkçe gövdeleme) + gömme + graf komşuluğu, karşılıklı sıra birleştirme. İlk turda bulunan varlıklarla ikinci sıçrama.
- **Tek model çağrısı:** model cümle numarası verir, alıntıyı kod kaynaktan kopyalar. Var olmayan numara atıf olmaz.
- **REQ-03:** her atıfta bağlantı, yayıncı, kaynak türü ve erişim tarihi.
- **REQ-04:** aynı konuda farklı sayı veren kaynaklar, yalnızca düşük güvenilirlikli kaynağa dayanan cevaplar ve kaynakta geçmeyen sayılar için uyarı. Çelişki denetimi sezgiseldir (sayısal farklar); metinsel çelişkileri yakalamaz.
- **Hata toleransı:** Neo4j kapalıysa kayıtlı graf ya da metin araması, gömme modeli yoksa BM25 + graf, veritabanı kapalıysa anlaşılır 503.
- Eski hat korunuyor: `.env` içinde `GRAPHRAG_MOTOR=klasik`.

## Ölçüm durumu

Yeni motor **gerçek modelle henüz ölçülmedi**: geliştirildiği ortamda sayfa metinleri, Ollama ve ekran kartı yoktu. Birim testleri ve model yerine taklit kullanılan uçtan uca deneme yalnızca kodun çalıştığını gösterir, doğruluk ve hız hakkında bir şey söylemez. Gerçek değerler `python -m src.olcum.otomatik` ile ölçülür.
