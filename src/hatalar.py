"""Hata sınıflandırma: kök sebep -> kod -> (HTTP durumu, kullanıcıya söylenecek mesaj).

Neden var: Ollama kapalıyken, Neo4j kapalıyken ve model yavaşken kullanıcıya aynı "hata" demek yerine ne olduğunu
ve ne yapacağını söylemek, telemetrideki `agent_logs.error_code` alanında da sebebi ayırt etmek için.
İstisna sınıfları adıyla tanınır (requests, httpx, neo4j kurulu olmasa da bu modül çalışır)."""
from __future__ import annotations

KODLAR: dict[str, tuple[int, str]] = {
    "model_servisi_yok": (503, "Model servisine (Ollama) ulaşılamadı. Ollama çalışıyor mu?"),
    "model_zaman_asimi": (504, "Model zamanında cevap vermedi. Biraz bekleyip tekrar dene."),
    "model_hatasi": (502, "Model servisi hata döndürdü. Model yüklü mü? (ollama list)"),
    "graf_veritabani_yok": (503, "Graf veritabanına (Neo4j) ulaşılamadı. Neo4j çalışıyor mu?"),
    "veri_yok": (503, "Kaynak sayfa metinleri yok. Kurulumdaki veri indirme adımını çalıştır "
                      "(python -m src.toplama.indir)."),
    "ajan_yok": (502, "Ajan servisine ulaşılamadı."),
    "ajan_zaman_asimi": (504, "Ajan servisi zamanında cevap vermedi."),
    "veritabani_yok": (503, "Kayıt veritabanına (PostgreSQL) ulaşılamadı. PostgreSQL çalışıyor mu?"),
    "beklenmeyen_hata": (500, "Beklenmeyen bir hata oluştu."),
}

_ZAMAN_ASIMI = {"Timeout", "ReadTimeout", "ConnectTimeout", "TimeoutException", "TimeoutError"}
_NEO4J = {"ServiceUnavailable", "SessionExpired", "AuthError", "DriverError"}
_BAGLANTI = {"ConnectionError", "ConnectError", "NetworkError"}
_HTTP = {"HTTPError", "HTTPStatusError"}


def siniflandir(hata: BaseException) -> str:
    """İstisnayı bir KODLAR anahtarına çevirir. Daha önce sınıflandırılmışsa (`kod` özniteliği) onu korur."""
    kod = getattr(hata, "kod", None)
    if kod in KODLAR:
        return kod
    adlar = {c.__name__ for c in type(hata).__mro__}
    if adlar & _ZAMAN_ASIMI:
        return "model_zaman_asimi"
    if adlar & _NEO4J:
        return "graf_veritabani_yok"
    if adlar & _BAGLANTI:
        return "model_servisi_yok"
    if adlar & _HTTP:
        return "model_hatasi"
    return "beklenmeyen_hata"


def durum_ve_mesaj(kod: str) -> tuple[int, str]:
    return KODLAR.get(kod, KODLAR["beklenmeyen_hata"])
