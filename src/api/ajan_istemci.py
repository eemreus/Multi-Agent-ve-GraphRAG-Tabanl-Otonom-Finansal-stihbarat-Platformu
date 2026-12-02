"""Gateway'in GraphRAG ajan servisini HTTP ile çağıran istemcisi. SorServisi'ne cevapla_fn olarak verilir."""
from __future__ import annotations

import os

import httpx

from src.graphrag.pipeline import Sonuc


class AjanHatasi(RuntimeError):
    """Ajan servisine ulaşılamadı ya da hata döndürdü."""


class AjanZamanAsimi(AjanHatasi):
    pass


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
            raise AjanHatasi(f"Ajan servisi {r.status_code} döndürdü.")
        return r.json()

    def __call__(self, soru: str, derinlik: int | None = None, yontem: str = "graphrag") -> Sonuc:
        govde: dict = {"soru": soru, "yontem": yontem}
        if derinlik is not None:
            govde["derinlik"] = derinlik
        d = self._istek("POST", "/cevapla", json=govde)
        return Sonuc(d["cevap"], d["atiflar"], d["gecikme_ms"], d["kanit_sayisi"], [], d["atilan_atif"],
                     d.get("tokens_in", 0), d.get("tokens_out", 0), d.get("kaynaklar", []))

    def graf(self, ara: str = "", derinlik: int = 1, sinir: int = 80) -> dict:
        """Bilgi grafiğinden düğüm ve ilişkiler ({"dugumler": [...], "iliskiler": [...]})."""
        return self._istek("GET", "/graf", params={"ara": ara, "derinlik": derinlik, "sinir": sinir})

    @classmethod
    def ortamdan(cls) -> "AjanIstemcisi | None":
        """AGENT_URL tanımlıysa uzak ajanı kullanır; yoksa None (tek parça çalışma)."""
        url = os.getenv("AGENT_URL")
        return cls(url, os.getenv("INTERNAL_TOKEN", "")) if url else None
