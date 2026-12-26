"""Gerçek GraphRAG hattını (Neo4j + Ollama + sayfa metinleri) kurar. Hem tek parça API hem de ajan servisi kullanır."""
from __future__ import annotations

import os


# Atıf doğrulama, istem ya da arama mantığı değişince bir artırılır: Redis'teki eski cevaplar bu sayede geçersiz olur.
HAT_SURUMU = "5"  # 5: ortak cevap biçimi kuralı (src/cevap_bicimi.py)


HIBRIT_PARCA = 6  # hibrit erişimde vektör aramasından alınan parça sayısı


def model_adi() -> str:
    return os.getenv("OLLAMA_MODEL", "llama3.1:8b")


def hibrit_acik_mi() -> bool:
    """GRAPHRAG_HIBRIT=1: graftan gelen aday sayfalara vektör aramasının sayfaları da eklenir. Varsayılan kapalı:
    Sıla'nın bilgisayarında `python -m src.graphrag.degerlendir --hibrit` ile ölçülüp F1 artarsa açılır."""
    return os.getenv("GRAPHRAG_HIBRIT", "0") == "1"


def gomme_pasaj_acik_mi() -> bool:
    """GRAPHRAG_PASAJ=gomme: aday sayfaların parçaları anahtar sözcük yerine gömme benzerliğiyle sıralanır.
    Varsayılan kapalı; `python -m src.olcum.erisim` ve `degerlendir --gomme` ile ölçülüp kazanç görülürse açılır."""
    return os.getenv("GRAPHRAG_PASAJ", "anahtar") == "gomme"


def cevap_modu() -> str:
    """GRAPHRAG_MOD: json (varsayılan, modelden JSON + atıf), sade (düz cevap, atıf kaynaktan türetilir) ya da
    sade_iliski (sade + graf ilişkileri istemde). Ölçülüp kazanç görülmeden varsayılan değişmez."""
    m = os.getenv("GRAPHRAG_MOD", "json")
    return m if m in ("json", "sade", "sade_iliski") else "json"


def hat_etiketi() -> str:
    """Önbellek anahtarına giren sürüm: model, hat sürümü ve hibrit durumu değişince eski cevaplar geçersiz olur."""
    return f"{model_adi()}:hat{HAT_SURUMU}" + (":hibrit" if hibrit_acik_mi() else "") \
        + (":gomme" if gomme_pasaj_acik_mi() else "") + ("" if cevap_modu() == "json" else f":{cevap_modu()}")


def hazirlik_denetimi() -> dict:
    """Bileşen durumu (GET /hazir). Her bileşen ayrı denenir; biri çökse diğerinin durumu yine görünür.
    Süre sınırı 3 sn: kapalı servis arayüzü bekletmez."""
    import requests

    model, url = model_adi(), os.getenv("OLLAMA_URL", "http://localhost:11434")
    try:
        r = requests.get(f"{url}/api/tags", timeout=3)
        r.raise_for_status()
        adlar = [m.get("name", "") for m in r.json().get("models", [])]
        yuklu = model in adlar or f"{model}:latest" in adlar
        ollama = {"durum": "ok" if yuklu else "model_yok", "model": model, "yuklu": yuklu}
    except Exception as e:
        from src.hatalar import siniflandir
        ollama = {"durum": "hata", "model": model, "yuklu": False, "kod": siniflandir(e)}
    try:
        from neo4j import GraphDatabase
        sur = GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                                   auth=(os.getenv("NEO4J_USER", "neo4j"),
                                         os.getenv("NEO4J_PASSWORD", "paragoz-dev-sifre")),
                                   connection_timeout=3)
        try:
            sur.verify_connectivity()
        finally:
            sur.close()
        graf = {"durum": "ok"}
    except Exception as e:
        from src.hatalar import siniflandir
        graf = {"durum": "hata", "kod": siniflandir(e)}
    return {"model": ollama, "graf": graf, "hibrit": hibrit_acik_mi(), "gomme": gomme_pasaj_acik_mi()}


def gercek_cevapla():
    """soru -> Sonuc çağrılabilirini döndürür (Neo4j ve Ollama açık olmalı)."""
    from src.graf.extractor import ollama_generate_ayrintili, ollama_generate_duz
    from src.graf.writer import neo4j_reader, neo4j_runner
    from src.graphrag.degerlendir import sayfa_okuyucu
    from src.graphrag.pipeline import VARSAYILAN_DERINLIK, Sonuc, cevapla, pasaj_sec_gomme

    model, url = model_adi(), os.getenv("OLLAMA_URL", "http://localhost:11434")
    _, driver = neo4j_runner(os.getenv("NEO4J_URI", "bolt://localhost:7687"), os.getenv("NEO4J_USER", "neo4j"),
                             os.getenv("NEO4J_PASSWORD", "paragoz-dev-sifre"))
    okuyucu, sayfa = neo4j_reader(driver), sayfa_okuyucu()

    vektor_hatti = {}
    zaman_asimi = float(os.getenv("OLLAMA_TIMEOUT_SN", "120"))

    def indeks():
        """İndeks ilk istekte kurulur; results/vektor-indeks.json varsa oradan okunur (src.rag.cli indeks ile
        hazırlanır), yoksa tüm sayfalar vektörlenir (uzun sürer)."""
        from src.rag import vektor
        if "indeks" not in vektor_hatti:
            vektor_hatti["indeks"] = vektor.Indeks.kur(vektor.sayfalari_yukle("data/ham"))
        return vektor_hatti["indeks"]

    def vektor_cevapla(soru: str, uret):
        """Vektör RAG baseline'ı (aynı model, aynı korpus)."""
        from src.rag import vektor
        v = vektor.cevapla(soru, indeks(), generate=uret)
        return Sonuc(v["answer"], [], v["latency_ms"], len(v["retrieved"]), [], 0, kaynaklar=v["retrieved"])

    def vektor_sayfalari(soru: str) -> list[str]:
        """Hibrit erişim: soruya en yakın parçaların sayfaları (tekrarsız, sıralı)."""
        return list(dict.fromkeys(p.source_id for p in indeks().ara(soru, HIBRIT_PARCA)))

    def cevapla_sayarak(soru: str, derinlik: int = VARSAYILAN_DERINLIK, yontem: str = "graphrag"):
        """Bu sorunun tüm model çağrılarının token toplamını sonuca yazar (her istek kendi sayacını kullanır)."""
        sayac = [0, 0]

        def uret(p: str) -> str:
            metin, girdi, cikti = ollama_generate_ayrintili(p, model, url, zaman_asimi)
            sayac[0] += girdi
            sayac[1] += cikti
            return metin

        def uret_duz(p: str) -> str:  # JSON'a zorlanmayan düz cevap (vektör RAG ve sade mod)
            metin, girdi, cikti = ollama_generate_duz(p, model, url, zaman_asimi)
            sayac[0] += girdi
            sayac[1] += cikti
            return metin
        if yontem == "vektor":
            s = vektor_cevapla(soru, uret_duz)
        else:
            pasaj_fn = None
            if gomme_pasaj_acik_mi():
                pasaj_fn = lambda q, adaylar: pasaj_sec_gomme(q, adaylar, indeks().ara)
            s = cevapla(okuyucu, soru, uret, sayfa, derinlik, vektor_sayfalari if hibrit_acik_mi() else None, pasaj_fn,
                       cevap_modu(), uret_duz)
        s.tokens_in, s.tokens_out = sayac
        return s
    return cevapla_sayarak
