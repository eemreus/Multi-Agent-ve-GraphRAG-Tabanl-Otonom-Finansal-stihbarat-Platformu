### Cevap analizi (40 soru)

| Ölçüt | GraphRAG | Vektör RAG |
|---|---|---|
| Ortalama F1 | 0,44 | 0,51 |
| Ortalama kesinlik (cevabın doğru kelime payı) | 0,54 | 0,57 |
| Ortalama duyarlılık (altın cevabın cevapta bulunan payı) | 0,53 | 0,58 |
| Ortalama kelime sayısı (altın cevap 7,7) | 6,9 | 8,6 |

### GraphRAG cevap sınıfları

| Sınıf | Soru |
|---|---|
| dogru | 9 |
| dogru_ama_uzun | 5 |
| kismi | 8 |
| yanlis | 13 |
| kanit_yok_dedi | 5 |

Kanıtın pasajlarda bulunduğu (≥%90) soru: 28; bunların 16'inde GraphRAG F1 < 0,5.

### En düşük F1'li örnekler

| Soru | Altın cevap | GraphRAG | Vektör RAG | F1 (graf/vektör) | Sınıf |
|---|---|---|---|---|---|
| S14 | Esas Holding A.Ş.; Sabancı Holding'den ayrılan Şevket Sabancı ve ailesi | Kanıt yok | Bilgi yok. | 0,00/0,00 | kanit_yok_dedi |
| S15 | Minnesota Üniversitesi (ABD) | Kanıt yok | Bilgi yok. | 0,00/0,00 | kanit_yok_dedi |
| S18 | Air Europa (IAG yüzde 20 paya sahip) | Kanıt yok | Bilgi yok. | 0,00/0,00 | kanit_yok_dedi |
| S20 | Evet: bir köşe yazısı 104 uçak der (2023 verileri), 2026 tarihli haber 31 Mart 2026 itibar… | Kanat üstü motor, yedek motor ve motor bakım hizmeti alımına yönelik ihalede GE Aerospace … | Pegasus’un Filosu Önemli Ölçüde Büyüyecek başlıklı parça 127 uçaktan oluşan bir filoya sah… | 0,00/0,12 | yanlis |
| K13 | Tüpraş; 121,3 milyar lira | Mustafa Özturan | Bilgi yok. | 0,00/0,00 | yanlis |
| K15 | Arçelik; yaklaşık 200 milyon euro yatırım; 4,6 milyar lira net dönem zararı | Kanıt yok | Arçelik'in Manisa üretim kampüsü içerisinde son 5 yılda yaptığı yaklaşık 200 milyon euro y… | 0,00/0,30 | kanit_yok_dedi |
| K19 | Evet: Mart 2026 genel kurul haberi onu bağımsız üye olarak sayar, sonraki KAP bildirimi ke… | Kanıt yok | Koç Holding'de (KCHOL) 18 Mart 2026 tarihli olağan genel kurul toplantısında bağımsız yöne… | 0,00/0,32 | kanit_yok_dedi |
| S19 | Evet: Dünya başlığı 114 adede çıktığını yazar, Pegasus basın bülteni ve metin toplam 150 u… | 150 | Pegasus’un Airbus siparişi toplamda 150 uçağı içerecek şekilde genişledi. | 0,08/0,12 | yanlis |
| S09 | Genel Müdür (Mali) Yardımcısı | Uçuş İşletme Başkanı (Baş Pilot) ve Genel Havacılık (VIP Uçakları) Operasyon Başkanı | THY Genel Müdür Yardımcısı olarak atanan Prof. Dr. Şeker finansman, hazine operasyonları, … | 0,12/0,22 | yanlis |
| K09 | %39,72; bilançodaki borçluluk seviyesinin düşmesine | Sabancı Holding'in Akçansa'da satışa konu olan payı yüzde 39,72 ve Zaimler'e göre satışlar… | Sabancı Holding'in Akçansa'da satışa konu olan payı yüzde 39,72. | 0,17/0,22 | kismi |
| S11 | Yaklaşık 175 uçak; 31 Mart 2026'da 129 uçak | 175 | Pegasus’un satın alma anlaşmasını açıkladığında 127 uçaktan oluşan bir filoya sahipti. Sma… | 0,20/0,00 | yanlis |
| S08 | Sabancı Holding'den ayrılan Şevket Sabancı ve ailesi | Esas Holding | Şevket Sabancı. | 0,20/0,40 | yanlis |
