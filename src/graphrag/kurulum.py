"""Gerçek GraphRAG hattını (Neo4j + Ollama + sayfa metinleri) kurar. Hem tek parça API hem de ajan servisi kullanır."""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from src.ortam import neo4j_ayarlari

log = logging.getLogger(__name__)
GRAF_YENILEME_SN = 300


# Atıf doğrulama, istem ya da arama mantığı değişince bir artırılır: Redis'teki eski cevaplar bu sayede geçersiz olur.
HAT_SURUMU = "5"


HIBRIT_PARCA = 6  # hibrit erişimde vektör aramasından alınan parça sayısı


def motor_turu() -> str:
    """GRAPHRAG_MOTOR=v2 (varsayılan, src/graphrag/motor.py) ya da klasik (src/graphrag/pipeline.py)."""
    return "klasik" if os.getenv("GRAPHRAG_MOTOR") == "klasik" else "v2"


def model_adi() -> str:
    if motor_turu() == "v2":
        from src.graphrag.motor import Ayar
        return Ayar.yukle().model
    return os.getenv("OLLAMA_MODEL") or "llama3.1:8b"


def hibrit_acik_mi() -> bool:
    """GRAPHRAG_HIBRIT=1: graftan gelen aday sayfalara vektör aramasının sayfaları da eklenir. Varsayılan kapalı:
    Sıla'nın bilgisayarında `python -m src.graphrag.degerlendir --hibrit` ile ölçülüp F1 artarsa açılır."""
    return os.getenv("GRAPHRAG_HIBRIT", "0") == "1"


def gomme_pasaj_acik_mi() -> bool:
    """GRAPHRAG_PASAJ=gomme: aday sayfaların parçaları anahtar sözcük yerine gömme benzerliğiyle sıralanır.
    Varsayılan kapalı; `python -m src.olcum.erisim` ve `degerlendir --gomme` ile ölçülüp kazanç görülürse açılır."""
    return os.getenv("GRAPHRAG_PASAJ", "anahtar") == "gomme"


def hat_etiketi() -> str:
    """Önbellek anahtarına giren sürüm: model, hat sürümü ve hibrit durumu değişince eski cevaplar geçersiz olur."""
    v2 = ""
    if motor_turu() == "v2":
        from src.graphrag.motor import Ayar
        v2 = f":v2-{Ayar.yukle().etiket()}"
    return f"{model_adi()}:hat{HAT_SURUMU}{v2}" + (":hibrit" if hibrit_acik_mi() else "") \
        + (":gomme" if gomme_pasaj_acik_mi() else "")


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
        uri, kullanici, parola = neo4j_ayarlari()
        sur = GraphDatabase.driver(uri, auth=(kullanici, parola), connection_timeout=3)
        try:
            sur.verify_connectivity()
        finally:
            sur.close()
        graf = {"durum": "ok"}
    except Exception as e:
        from src.hatalar import siniflandir
        graf = {"durum": "hata", "kod": siniflandir(e)}
    sayfa = sum(1 for _ in Path("data/ham").glob("*/*.txt"))
    return {"model": ollama, "graf": graf, "hibrit": hibrit_acik_mi(), "gomme": gomme_pasaj_acik_mi(),
            "motor": motor_turu(), "sayfa_sayisi": sayfa}


class VeriYok(RuntimeError):
    kod = "veri_yok"


class MotorYoneticisi:
    """v2 motorunu ilk istekte kurar, grafı belirli aralıkla yeniler. Neo4j'ye ulaşılamazsa data/cikarim
    önbelleğindeki graf, o da yoksa yalnızca metin araması kullanılır ve cevaba uyarı eklenir."""

    def __init__(self, motor_kur=None):
        self._kur = motor_kur or self._gercek_kur
        self._kilit = threading.Lock()
        self._motor, self._zaman, self.graf_uyarisi = None, 0.0, False

    def _graf_yukle(self):
        from src.graphrag.bellek_graf import BellekGraf
        try:
            from src.graf.writer import neo4j_reader, neo4j_runner
            _, driver = neo4j_runner(*neo4j_ayarlari())
            try:
                graf = BellekGraf.neo4jden(neo4j_reader(driver))
            finally:
                driver.close()
            self.graf_uyarisi = False
            return graf
        except Exception as e:
            log.warning("Neo4j okunamadı, önbellekteki graf kullanılıyor: %s", type(e).__name__)
            self.graf_uyarisi = True
            return BellekGraf.onbellekten()

    def _gercek_kur(self):
        from src.graphrag.korpus import sayfalari_oku
        from src.graphrag.motor import Motor
        sayfalar = sayfalari_oku("data/ham")
        if not sayfalar:
            raise VeriYok("data/ham altında sayfa metni yok")
        motor = Motor(sayfalar, self._graf_yukle())
        motor.indeks_hazirla()
        return motor

    def motor(self):
        with self._kilit:
            yas = time.monotonic() - self._zaman
            if self._motor is None or yas > (30 if self.graf_uyarisi else GRAF_YENILEME_SN):
                if self._motor is None:
                    self._motor = self._kur()
                else:
                    eski = self._motor
                    graf = self._graf_yukle()
                    if not self.graf_uyarisi:
                        eski.graf = graf
                        eski.parca_varliklari = [set(graf.bagla(p.metin, 30)) for p in eski.parcalar]
                self._zaman = time.monotonic()
            return self._motor

    def cevapla(self, soru: str, derinlik: int):
        s = self.motor().cevapla(soru, derinlik)
        if self.graf_uyarisi:
            s.uyarilar.append({"tur": "kismi_calisma",
                               "mesaj": "Graf veritabanına ulaşılamadı; kayıtlı graf/metin araması kullanıldı."})
        return s


def gercek_cevapla():
    """soru -> Sonuc çağrılabilirini döndürür (Ollama açık olmalı; Neo4j kapalıysa uyarıyla devam eder)."""
    from src.graf.extractor import ollama_generate_ayrintili
    from src.graf.writer import neo4j_reader, neo4j_runner
    from src.graphrag.degerlendir import sayfa_okuyucu
    from src.graphrag.pipeline import VARSAYILAN_DERINLIK, Sonuc, cevapla, pasaj_sec_gomme

    model, url = model_adi(), os.getenv("OLLAMA_URL", "http://localhost:11434")
    v2 = MotorYoneticisi() if motor_turu() == "v2" else None
    okuyucu = None
    if v2 is None:
        _, driver = neo4j_runner(*neo4j_ayarlari())
        okuyucu = neo4j_reader(driver)
    sayfa = sayfa_okuyucu()
    vektor_hatti = {}
    zaman_asimi = float(os.getenv("OLLAMA_TIMEOUT_SN", "120"))

    def indeks():
        """İndeks ilk istekte kurulur; results/vektor-indeks.json varsa oradan okunur (src.rag.cli indeks ile
        hazırlanır), yoksa tüm sayfalar vektörlenir (uzun sürer)."""
        from src.rag import vektor
        if "indeks" not in vektor_hatti:
            sayfalar = vektor.sayfalari_yukle("data/ham")
            if not sayfalar:
                raise VeriYok("data/ham altında sayfa metni yok")
            vektor_hatti["indeks"] = vektor.Indeks.kur(sayfalar)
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
        if yontem == "vektor":
            from src.rag import vektor

            def duz_uret(p: str) -> str:  # baseline düz metin ister (JSON kipi cevabı bozar)
                sonuc = vektor.ollama_generate_ayrintili(p, model)
                sayac[0] += sonuc[1]
                sayac[1] += sonuc[2]
                return sonuc[0]
            s = vektor_cevapla(soru, duz_uret)
        elif v2 is not None:
            s = v2.cevapla(soru, derinlik)
            sayac = [s.tokens_in, s.tokens_out]
        else:
            pasaj_fn = None
            if gomme_pasaj_acik_mi():
                pasaj_fn = lambda q, adaylar: pasaj_sec_gomme(q, adaylar, indeks().ara)
            s = cevapla(okuyucu, soru, uret, sayfa, derinlik, vektor_sayfalari if hibrit_acik_mi() else None, pasaj_fn)
        s.tokens_in, s.tokens_out = sayac
        return kaynak_ekle(s, kunyeler())

    def kunyeler() -> dict:
        from src.graphrag.korpus import kunyeleri_oku
        if "kunye" not in vektor_hatti:
            vektor_hatti["kunye"] = kunyeleri_oku("data/ham")
        return vektor_hatti["kunye"]
    return cevapla_sayarak


def kaynak_ekle(sonuc, kunyeler: dict):
    """REQ-03: her atıfa ve bakılan her sayfaya bağlantı, erişim tarihi ve yayıncı ekler."""
    sonuc.atiflar = [{**kunyeler.get(a["source_id"], {}), **a} for a in sonuc.atiflar]
    sonuc.kaynak_bilgileri = [{"source_id": sid, **kunyeler.get(sid, {})} for sid in sonuc.kaynaklar]
    return sonuc
