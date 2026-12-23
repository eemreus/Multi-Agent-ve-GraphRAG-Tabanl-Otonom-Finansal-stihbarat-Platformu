"""Soru-cevap servisi: GraphRAG hattını API için sarar. FastAPI gerektirmez, tek başına test edilir."""
from __future__ import annotations

import time
from typing import Callable

from src.hatalar import siniflandir

from .onbellek import onbellek_anahtari

MIN_SORU, MAKS_SORU = 3, 500
VARSAYILAN_DERINLIK = 2          # src.graphrag.pipeline.VARSAYILAN_DERINLIK ile aynı
YONTEMLER = ("graphrag", "vektor")


class GecersizSoru(ValueError):
    pass


def soru_temizle(metin: str | None) -> str:
    t = " ".join((metin or "").split())
    if not (MIN_SORU <= len(t) <= MAKS_SORU):
        raise GecersizSoru(f"Soru {MIN_SORU}-{MAKS_SORU} karakter arasında olmalı.")
    return t


def guven_etiketi(cevap: str, atiflar: list, atilan_atif: int, yontem: str = "graphrag",
                  uyarilar: list | None = None) -> str:
    """Cevabın güven mührü. Yalnızca sistemin gerçekten bildiği sinyallerden türetilir (uydurma puan yok):
      yuksek    en az 1 atıf kaynakta doğrulandı, hiçbiri elenmedi
      orta      atıf doğrulandı ama bazıları elendi, kaynaklar çelişiyor ya da güvenilirlik düşük
      dusuk     cevap var ama doğrulanmış atıf yok
      kanit_yok sistem "Kanıt yok" dedi
      atifsiz   vektör RAG atıf üretmez (karşılaştırma için çalışır)"""
    if yontem == "vektor":
        return "atifsiz"
    if (cevap or "").strip().lower().rstrip(".") == "kanıt yok":
        return "kanit_yok"
    if not atiflar:
        return "dusuk"
    if any(u.get("tur") == "dogrulanamayan" for u in uyarilar or []):
        return "dusuk"
    supheli = any(u.get("tur") in ("celiski", "dusuk_guvenilirlik") for u in uyarilar or [])
    return "yuksek" if atilan_atif == 0 and not supheli else "orta"


class SorServisi:
    """cevapla_fn(soru) -> src.graphrag.pipeline.Sonuc.
    telemetri(olay): her istek için çağrılır (src.api.telemetri.AgentLogYazici agent_logs'a yazar).
    onbellek: get(anahtar)/set(anahtar, deger) arayüzlü nesne (src.api.onbellek). `surum` değişince
    (model, istem ya da graf güncellenince) eski cevaplar kullanılmaz."""

    def __init__(self, cevapla_fn: Callable, telemetri: Callable[[dict], None] | None = None,
                 onbellek=None, surum: str = "v1"):
        self.cevapla_fn = cevapla_fn
        self.telemetri = telemetri or (lambda olay: None)
        self.onbellek = onbellek
        self.surum = surum

    def sor(self, metin: str, derinlik: int | None = None, yontem: str = "graphrag") -> dict:
        """derinlik (1-3) ve yontem varsayılan değilse cevapla_fn'e anahtar sözcükle iletilir ve önbellek
        anahtarına girer (farklı derinlik farklı cevap verebilir)."""
        soru = soru_temizle(metin)
        if yontem not in YONTEMLER:
            raise GecersizSoru(f"Yöntem {' ya da '.join(YONTEMLER)} olmalı.")
        if derinlik is not None and not 1 <= int(derinlik) <= 3:
            raise GecersizSoru("Graf derinliği 1, 2 ya da 3 olmalı.")
        ek: dict = {}
        if derinlik is not None and int(derinlik) != VARSAYILAN_DERINLIK:
            ek["derinlik"] = int(derinlik)
        if yontem != "graphrag":
            ek["yontem"] = yontem
        anahtar = onbellek_anahtari(soru, self.surum + "".join(f"|{k}={v}" for k, v in sorted(ek.items())))
        ozet = {"soru_ozeti": anahtar[:12]}  # ham soru loga yazılmaz
        t0 = time.perf_counter()
        if self.onbellek is not None:
            kayit = self.onbellek.get(anahtar)
            if kayit is not None:
                gecikme = int((time.perf_counter() - t0) * 1000)
                self.telemetri({"agent_name": "graphrag", "event_type": "sor_onbellek", "latency_ms": gecikme,
                                "error_code": None, "payload": ozet})
                return {**kayit, "gecikme_ms": gecikme, "onbellek": True, "token_sayisi": 0}
        hata, tokenlar = None, (None, None)
        try:
            s = self.cevapla_fn(soru, **ek)
            tokenlar = (getattr(s, "tokens_in", None), getattr(s, "tokens_out", None))
            uyarilar = list(getattr(s, "uyarilar", []) or [])
            yanit = {"uyarilar": uyarilar, "kaynak_bilgileri": list(getattr(s, "kaynak_bilgileri", []) or []),
                     "cevap": s.cevap, "atiflar": s.atiflar, "atilan_atif": s.atilan_atif,
                     "kanit_sayisi": s.kanit_sayisi, "kaynaklar": list(getattr(s, "kaynaklar", []) or []),
                     "guven": guven_etiketi(s.cevap, s.atiflar, s.atilan_atif, yontem, uyarilar),
                     "yontem": yontem, "derinlik": int(derinlik or VARSAYILAN_DERINLIK),
                     "token_sayisi": int((tokenlar[0] or 0) + (tokenlar[1] or 0))}
        except Exception as e:  # model ya da graf hatası kullanıcıya ham gitmez
            hata = siniflandir(e)  # sebep kodu (model_servisi_yok, graf_veritabani_yok...): agent_logs.error_code
            raise
        finally:
            gecikme = int((time.perf_counter() - t0) * 1000)
            self.telemetri({"agent_name": "graphrag", "event_type": "sor", "latency_ms": gecikme,
                            "tokens_in": tokenlar[0], "tokens_out": tokenlar[1],
                            "error_code": hata, "payload": ozet})
        # Yalnızca kanıtlı cevap saklanır: hata yukarıda raise ile çıktı; atıfsız ya da "Kanıt yok"
        # cevabı saklamak kötü sonucu önbellek süresince (1 saat) tekrarlatırdı.
        kismi = any(u.get("tur") == "kismi_calisma" for u in yanit["uyarilar"])  # eksik çalışmayla üretilen saklanmaz
        if self.onbellek is not None and yanit["guven"] in ("yuksek", "orta") and not kismi:
            self.onbellek.set(anahtar, yanit)
        return {**yanit, "gecikme_ms": gecikme, "onbellek": False}
