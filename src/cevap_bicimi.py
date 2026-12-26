"""GraphRAG ve vektör RAG istemlerinin ortak cevap biçimi kuralı.

cevap-analizi (results/cevap-analizi.csv) gösterdi ki GraphRAG'in kaybının önemli bir kısmı biçimden geliyor: tek
değer istenen yerde tam cümle yazmak ("Pegasus'un sermayesinin yüzde 52,81'i ... aittir." F1 0,27, "52,81" F1 1,00),
çok parçalı sorularda yalnızca ilk parçayı vermek ("175", beklenen "175 uçak; 129 uçak"). Kural iki sisteme AYNI
verilir ki karşılaştırma adil kalsın. Örnekler test setinden değil, uydurma şirketlerden alınmıştır.
Kuralın ölçülmüş etkisi docs/15'te raporlanır."""

BICIM_KURALI = """CEVAP BİÇİMİ:
- Yalnızca sorulan bilgiyi yaz (ad, rakam, tarih, kısa ifade). Cümle kurma, soruyu tekrar etme.
- Metindeki yazımı koru: birimi ve parantez içindeki karşılığı da yaz.
- Soru birden fazla bilgi istiyorsa (örneğin "kim" ve "ne kadar") her bilgiyi ayrı yaz ve ";" ile ayır.
- Soru iki kaynağın birbiriyle uyuşup uyuşmadığını soruyorsa: değerler farklıysa "Evet:" ile başla ve her kaynağın verdiği değeri yaz; aynıysa "Hayır".
Örnekler:
Soru: Kuzey Çelik'in yeni tesisine ne kadar yatırım yapıldı? -> cevap: 12 milyar lira (400 milyon dolar)
Soru: Orman Gıda'nın CEO'su kim ve görevi ne zaman devraldı? -> cevap: Selim Aras; 3 Mart 2025"""


def kural_ekle(sablon: str) -> str:
    """Şablondaki {bicim} yerine kuralı koyar (başka {...} yer tutuculara dokunmaz)."""
    return sablon.replace("{bicim}", BICIM_KURALI)
