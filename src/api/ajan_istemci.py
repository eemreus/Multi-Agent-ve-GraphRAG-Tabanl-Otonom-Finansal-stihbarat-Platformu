"""Gateway'in GraphRAG ajan servisini HTTP ile çağıran istemcisi. SorServisi'ne cevapla_fn olarak verilir."""
from __future__ import annotations

import os

import httpx

from src.graphrag.pipeline import Sonuc
from src.hatalar import KODLAR


class AjanHatasi(RuntimeError):
    """Ajan servisine ulaşılamadı ya da hata döndürdü. `kod`: src.hatalar.KODLAR anahtarı (hata sebebi)."""

    def __init__(self, mesaj: str, kod: str = "ajan_yok"):
        super().__init__(mesaj)
        self.kod = kod


class AjanZamanAsimi(AjanHatasi):
    def __init__(self, mesaj: str = "Ajan servisi zamanında cevap vermedi."):
        super().__init__(mesaj, "ajan_zaman_asimi")


class AjanIstemcisi:
    def __init__(self, url: str, token: str, zaman_asimi: float = 300.0, istemci: httpx.Client | None = None):
        self.token = token
        self.http = istemci or httpx.Client(base_url=url.rstrip("/"), timeout=zaman_asimi)

    def _istek(self, yontem: str, yol: str, **kw) -> dict:
        try:
            r = self.http.request(yontem, yol, headers={"X-Internal-Token": self.token}, **kw)
        except httpx.TimeoutException as e:
            raise AjanZamanAsimi("Ajan servisi zamanında cevap vermedi.") from e
        except httpx.HTTPError as e:
            raise AjanHatasi("Ajan servisine ulaşılamadı.") from e
        if r.status_code != 200:
            kod, mesaj = None, f"Ajan servisi {r.status_code} döndürdü."
            try:  # ajan, hatayı {"detail": {"kod", "mesaj"}} olarak bildirir
                d = r.json().get("detail")
                if isinstance(d, dict) and d.get("kod") in KODLAR:
                    kod, mesaj = d["kod"], str(d.get("mesaj") or mesaj)
            except (ValueError, AttributeError):
                pass
            raise AjanHatasi(mesaj, kod or "ajan_yok")
        return r.json()

    def __call__(self, soru: str, derinlik: int | None = None, yontem: str = "graphrag") -> Sonuc:
        govde: dict = {"soru": soru, "yontem": yontem}
        if derinlik is not None:
            govde["derinlik"] = derinlik
        d = self._istek("POST", "/cevapla", json=govde)
        return Sonuc(d["cevap"], d["atiflar"], d["gecikme_ms"], d["kanit_sayisi"], [], d["atilan_atif"],
                     d.get("tokens_in", 0), d.get("tokens_out", 0), d.get("kaynaklar", []),
                     d.get("uyarilar", []), d.get("kaynak_bilgileri", []))

    def graf(self, ara: str = "", derinlik: int = 1, sinir: int = 80) -> dict:
        """Bilgi grafiğinden düğüm ve ilişkiler ({"dugumler": [...], "iliskiler": [...]})."""
        return self._istek("GET", "/graf", params={"ara": ara, "derinlik": derinlik, "sinir": sinir})

    def hazir(self) -> dict:
        """Ajanın bileşen durumu: {"model": {...}, "graf": {...}}. Ajana ulaşılamazsa AjanHatasi fırlar."""
        return self._istek("GET", "/hazir")

    @classmethod
    def ortamdan(cls) -> "AjanIstemcisi | None":
        """AGENT_URL tanımlıysa uzak ajanı kullanır; yoksa None (tek parça çalışma)."""
        url = os.getenv("AGENT_URL")
        return cls(url, os.getenv("INTERNAL_TOKEN", "")) if url else None
