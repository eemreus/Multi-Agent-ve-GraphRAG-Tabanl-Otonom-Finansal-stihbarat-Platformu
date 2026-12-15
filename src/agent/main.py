"""GraphRAG ajan servisi (iç servis). Çalıştırma: uvicorn src.agent.main:app --port 8001
Yalnızca gateway çağırır; dışarıya açılmaz. Gateway, X-Internal-Token başlığıyla kimliğini kanıtlar."""
from __future__ import annotations

import hmac
import logging
import os
from typing import Callable

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from src.hatalar import durum_ve_mesaj, siniflandir

log = logging.getLogger(__name__)


class AjanIstegi(BaseModel):
    soru: str = Field(..., min_length=3, max_length=500)
    derinlik: int | None = Field(default=None, ge=1, le=3, description="Graf geçiş derinliği (varsayılan 2)")
    yontem: str = Field(default="graphrag", pattern="^(graphrag|vektor)$")


class AjanYaniti(BaseModel):
    cevap: str
    atiflar: list[dict]
    atilan_atif: int
    kanit_sayisi: int
    gecikme_ms: float
    tokens_in: int = 0
    tokens_out: int = 0
    kaynaklar: list[str] = []


def hata_yaniti(e: Exception) -> HTTPException:
    """Beklenmeyen istisnayı kod + mesaj içeren HTTP hatasına çevirir. Gateway kodu okuyup kullanıcıya doğru mesajı
    gösterir; ham istisna metni (adres, parola parçası olabilir) dışarı gitmez, yalnızca sınıf adı loglanır."""
    kod = siniflandir(e)
    durum, mesaj = durum_ve_mesaj(kod)
    log.warning("ajan hatası: %s (%s)", kod, type(e).__name__)
    return HTTPException(durum, detail={"kod": kod, "mesaj": mesaj})


def uygulama_olustur(cevapla_fn: Callable | None = None, token: str | None = None,
                     graf_fn: Callable | None = None, hazir_fn: Callable | None = None) -> FastAPI:
    """cevapla_fn(soru, **ek) -> Sonuc. Verilmezse ilk istekte gerçek hat kurulur (Neo4j ve Ollama gerekir).
    graf_fn(ara, derinlik, sinir) -> {"dugumler", "iliskiler"}; verilmezse Neo4j'den okunur."""
    app = FastAPI(title="ParaGöz GraphRAG Ajanı", version="0.1.0", description="İç servis: gateway dışında çağrılmaz.")
    durum = {"fn": cevapla_fn, "graf": graf_fn, "hazir": hazir_fn}
    beklenen = token if token is not None else os.getenv("INTERNAL_TOKEN", "")

    def kimlik(x_internal_token: str | None = Header(default=None)) -> None:
        # Token tanımlı değilse servis kapalı sayılır: açık bırakmak yerine reddederiz.
        if not beklenen or not hmac.compare_digest((x_internal_token or "").encode(), beklenen.encode()):
            raise HTTPException(401, "Geçersiz iç servis anahtarı.")

    @app.get("/saglik", tags=["sistem"])
    def saglik() -> dict:
        return {"durum": "ok", "servis": "graphrag-ajan"}

    @app.post("/cevapla", response_model=AjanYaniti, tags=["ajan"], dependencies=[Depends(kimlik)])
    def cevapla(istek: AjanIstegi) -> AjanYaniti:
        ek = {}
        if istek.derinlik is not None:
            ek["derinlik"] = istek.derinlik
        if istek.yontem != "graphrag":
            ek["yontem"] = istek.yontem
        try:
            if durum["fn"] is None:
                from src.graphrag.kurulum import gercek_cevapla
                durum["fn"] = gercek_cevapla()
            s = durum["fn"](istek.soru, **ek)
        except Exception as e:  # Ollama/Neo4j hataları kodlu cevaba çevrilir
            raise hata_yaniti(e) from e
        return AjanYaniti(cevap=s.cevap, atiflar=s.atiflar, atilan_atif=s.atilan_atif,
                          kanit_sayisi=s.kanit_sayisi, gecikme_ms=s.gecikme_ms,
                          tokens_in=s.tokens_in, tokens_out=s.tokens_out, kaynaklar=list(s.kaynaklar or []))

    @app.get("/graf", tags=["ajan"], dependencies=[Depends(kimlik)], summary="Bilgi grafiği görünümü")
    def graf(ara: str = "", derinlik: int = 1, sinir: int = 80) -> dict:
        try:
            if durum["graf"] is None:
                durum["graf"] = _neo4j_graf()
            return durum["graf"](ara, derinlik, sinir)
        except Exception as e:
            raise hata_yaniti(e) from e

    @app.get("/hazir", tags=["sistem"], dependencies=[Depends(kimlik)],
             summary="Bileşenler hazır mı? (model servisi, model yüklü mü, graf veritabanı)")
    def hazir() -> dict:
        if durum["hazir"] is None:
            from src.graphrag.kurulum import hazirlik_denetimi
            durum["hazir"] = hazirlik_denetimi
        return durum["hazir"]()

    return app


def _neo4j_graf() -> Callable:
    from src.agent.graf import graf_getir
    from src.graf.writer import neo4j_reader, neo4j_runner

    _, driver = neo4j_runner(os.getenv("NEO4J_URI", "bolt://localhost:7687"), os.getenv("NEO4J_USER", "neo4j"),
                             os.getenv("NEO4J_PASSWORD", "paragoz-dev-sifre"))
    okuyucu = neo4j_reader(driver)
    return lambda ara, derinlik, sinir: graf_getir(okuyucu, ara, derinlik, sinir)


app = uygulama_olustur()
