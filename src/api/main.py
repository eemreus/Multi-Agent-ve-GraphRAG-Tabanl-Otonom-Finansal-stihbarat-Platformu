"""ParaGöz API. Çalıştırma: uvicorn src.api.main:app --reload   (Swagger: http://localhost:8000/docs)
Ortam: API_KEYS=anahtar1,anahtar2  (istemci X-API-Key başlığıyla gönderir).

Uçlar: /sor (tek seferlik soru-cevap), /arastirmalar (geçmiş: CRUD), /graf, /deneyler, /sistem.
Tarayıcıdaki React arayüzü (frontend/) bu uçları kullanır; CORS_ORIGINS ile izin verilen adresler tanımlanır."""
from __future__ import annotations

import logging
import os
from typing import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from src.hatalar import durum_ve_mesaj, siniflandir

from .arastirma import GecersizGirdi, baslik_temizle, not_temizle
from .guvenlik import ApiAnahtarlari, HizSiniri
from .servis import GecersizSoru, SorServisi


log = logging.getLogger(__name__)


def http_hatasi(e: Exception) -> HTTPException:
    """Ajan, model ya da graf hatasını sebebine göre HTTP hatasına çevirir (503 servis yok, 504 zaman aşımı,
    502 kötü cevap). Kod X-Hata-Kodu başlığında da gider. Ham istisna metni kullanıcıya gitmez."""
    kod = siniflandir(e)
    durum, mesaj = durum_ve_mesaj(kod)
    if kod == "beklenmeyen_hata":
        log.exception("beklenmeyen hata: %s", type(e).__name__)
    return HTTPException(durum, mesaj, headers={"X-Hata-Kodu": kod})


class SoruIstegi(BaseModel):
    soru: str = Field(..., description="Türkçe soru (3-500 karakter)", examples=[
        "Murat Pınar daha önce hangi şirketin CEO'suydu?"])
    derinlik: int | None = Field(default=None, ge=1, le=3, description="Graf geçiş derinliği (varsayılan 2)")
    yontem: str = Field(default="graphrag", pattern="^(graphrag|vektor)$",
                        description="graphrag (varsayılan) ya da vektor (karşılaştırma baseline'ı)")


class Atif(BaseModel):
    source_id: str
    quote: str
    url: str = ""
    erisim_tarihi: str = ""
    yayinci: str = ""
    baslik: str = ""
    kaynak_turu: str = ""
    guvenilirlik: float | None = None
    otomatik: bool = Field(default=False, description="Model cümle numarası vermedi; cevabı içeren cümle eklendi")


class Uyari(BaseModel):
    tur: str = Field(description="celiski, dusuk_guvenilirlik, dogrulanamayan ya da kismi_calisma")
    mesaj: str
    ornekler: list[Atif] = Field(default_factory=list)


class Kaynak(BaseModel):
    source_id: str
    url: str = ""
    erisim_tarihi: str = ""
    yayinci: str = ""
    baslik: str = ""
    kaynak_turu: str = ""


class Yanit(BaseModel):
    cevap: str
    atiflar: list[Atif]
    atilan_atif: int = Field(description="Kaynakta doğrulanamayıp elenen atıf sayısı")
    kanit_sayisi: int
    gecikme_ms: int
    onbellek: bool = Field(default=False, description="Cevap önbellekten geldiyse true (model çağrılmadı)")
    kaynaklar: list[str] = Field(default_factory=list, description="Bakılan kaynak sayfa kimlikleri (vektör RAG)")
    guven: str = Field(default="dusuk", description="yuksek, orta, dusuk, kanit_yok ya da atifsiz")
    yontem: str = "graphrag"
    derinlik: int = 2
    token_sayisi: int = 0
    uyarilar: list[Uyari] = Field(default_factory=list)
    kaynak_bilgileri: list[Kaynak] = Field(default_factory=list)


class NotGuncelleme(BaseModel):
    """Gönderilen alanlar değişir; gönderilmeyenler olduğu gibi kalır. Boş metin alanı temizler."""
    baslik: str | None = Field(default=None, max_length=400)
    not_: str | None = Field(default=None, alias="not", max_length=4000)
    model_config = {"populate_by_name": True}


def varsayilan_ortam() -> dict:
    """Ortam değişkenlerinden gerçek bağımlılıkları kurar. İlk istekte çağrılır (Neo4j ve Ollama burada açılmaz)."""
    from src.graphrag.kurulum import gercek_cevapla, hat_etiketi, hazirlik_denetimi

    from . import arastirma, telemetri
    from .ajan_istemci import AjanIstemcisi
    from .onbellek import ortamdan as onbellek_ortamdan

    url = os.getenv("DATABASE_URL")
    pg = telemetri.Postgres(url) if url else None
    ajan = AjanIstemcisi.ortamdan()
    servis = SorServisi(ajan or gercek_cevapla(),
                        telemetri=telemetri.AgentLogYazici(pg.calistir) if pg else None,
                        onbellek=onbellek_ortamdan(),
                        surum=hat_etiketi())
    return {"servis": servis, "depo": arastirma.ortamdan(pg),
            "graf": ajan.graf if ajan else _yerel_graf(),
            "hazir": ajan.hazir if ajan else hazirlik_denetimi,
            "rapor": (lambda saat: telemetri.rapor(pg.sorgula, saat)) if pg else None}


def _yerel_graf() -> Callable:
    """Tek süreç modunda (AGENT_URL yok) grafı gateway kendisi okur; Neo4j ilk istekte açılır."""
    gorunum: dict = {}

    def getir(ara: str, derinlik: int, sinir: int) -> dict:
        if "fn" not in gorunum:
            from src.agent.graf import neo4j_graf_gorunumu
            gorunum["fn"] = neo4j_graf_gorunumu()
        return gorunum["fn"](ara, derinlik, sinir)
    return getir


def uygulama_olustur(servis: SorServisi | None = None, anahtarlar: ApiAnahtarlari | None = None,
                     sinirlayici: HizSiniri | None = None, depo=None, graf_fn: Callable | None = None,
                     rapor_fn: Callable[[int], dict] | None = None,
                     hazir_fn: Callable[[], dict] | None = None) -> FastAPI:
    app = FastAPI(title="ParaGöz API", version="0.2.0",
                  description="GraphRAG tabanlı finansal istihbarat: sorulara kaynaklı ve doğrulanmış cevap, "
                              "araştırma geçmişi, bilgi grafiği ve deney sonuçları.")
    izinli = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
              if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=izinli, allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["X-API-Key", "Content-Type"])
    try:  # veritabanı kapalıyken ham 500 yerine ne olduğunu söyleyen 503
        from sqlalchemy.exc import InterfaceError, OperationalError
    except ImportError:
        pass
    else:
        def veritabani_hatasi(_, e: Exception) -> JSONResponse:
            log.error("veritabanı hatası: %s", type(e).__name__)
            kod, mesaj = durum_ve_mesaj("veritabani_yok")
            return JSONResponse({"detail": mesaj}, status_code=kod)
        app.add_exception_handler(OperationalError, veritabani_hatasi)
        app.add_exception_handler(InterfaceError, veritabani_hatasi)
    durum = {"servis": servis, "depo": depo, "graf": graf_fn, "rapor": rapor_fn, "hazir_fn": hazir_fn,
             "hazir": False}
    anahtarlar = anahtarlar or ApiAnahtarlari.ortamdan()
    sinirlayici = sinirlayici or HizSiniri(maks=int(os.getenv("RATE_LIMIT_PER_MIN", "30")), pencere_sn=60)

    def hazirla() -> dict:
        """Servis verilmediyse bağımlılıklar ilk kullanımda ortamdan kurulur (testlerde enjekte edildikleri için
        Neo4j, Ollama ve veritabanı açılmaz). Depo verilmediyse bellekte tutulur."""
        if not durum["hazir"]:
            if durum["servis"] is None:
                gercek = varsayilan_ortam()
                for k in ("servis", "depo", "graf", "rapor"):
                    if durum[k] is None:
                        durum[k] = gercek[k]
                if durum["hazir_fn"] is None:
                    durum["hazir_fn"] = gercek["hazir"]
            if durum["depo"] is None:
                from .arastirma import BellekDeposu
                durum["depo"] = BellekDeposu()
            durum["hazir"] = True
        return durum

    def kimlik(x_api_key: str | None = Header(default=None)) -> str:
        if not anahtarlar.gecerli(x_api_key):
            raise HTTPException(401, "Geçersiz ya da eksik API anahtarı (X-API-Key başlığı).")
        izinli_mi, bekle = sinirlayici.izin(x_api_key)
        if not izinli_mi:
            raise HTTPException(429, "İstek sınırı aşıldı.", headers={"Retry-After": str(int(bekle) + 1)})
        return x_api_key

    def sor_calistir(istek: SoruIstegi) -> dict:
        try:
            return hazirla()["servis"].sor(istek.soru, istek.derinlik, istek.yontem)
        except GecersizSoru as e:
            raise HTTPException(422, str(e))
        except Exception as e:  # ajan, model ve graf hataları sebebine göre 502/503/504
            raise http_hatasi(e) from e

    def kullanici_ve_depo(anahtar: str) -> tuple[str, object]:
        depo_ = hazirla()["depo"]
        return depo_.kullanici(anahtar), depo_

    @app.get("/", include_in_schema=False)
    def kok() -> RedirectResponse:
        return RedirectResponse("/docs")

    @app.get("/saglik", tags=["sistem"], summary="Servis ayakta mı?")
    def saglik() -> dict:
        return {"durum": "ok"}

    @app.get("/giris", tags=["sistem"], summary="API anahtarı geçerli mi? (giriş ekranı kullanır)")
    def giris(_: str = Depends(kimlik)) -> dict:
        return {"durum": "ok"}

    @app.post("/sor", response_model=Yanit, tags=["soru-cevap"], summary="Soruyu kaynaklı cevapla (kaydetmez)")
    def sor(istek: SoruIstegi, _: str = Depends(kimlik)) -> Yanit:
        return Yanit(**sor_calistir(istek))

    # ---- Araştırma geçmişi (CRUD) ----
    @app.post("/arastirmalar", status_code=201, tags=["arastirmalar"],
              summary="Soruyu cevapla ve araştırma olarak kaydet (Create)")
    def arastirma_olustur(istek: SoruIstegi, anahtar: str = Depends(kimlik)) -> dict:
        yanit = Yanit(**sor_calistir(istek)).model_dump()
        kullanici, depo_ = kullanici_ve_depo(anahtar)
        return depo_.olustur(kullanici, " ".join(istek.soru.split()), yanit, istek.yontem, yanit["derinlik"])

    @app.get("/arastirmalar", tags=["arastirmalar"], summary="Araştırmalarımı listele (Read)")
    def arastirma_listele(ara: str | None = Query(default=None, max_length=100), sinir: int = Query(50, ge=1, le=100),
                          atla: int = Query(0, ge=0), anahtar: str = Depends(kimlik)) -> list[dict]:
        kullanici, depo_ = kullanici_ve_depo(anahtar)
        return depo_.listele(kullanici, ara, sinir, atla)

    @app.get("/arastirmalar/{kimlik_}", tags=["arastirmalar"], summary="Bir araştırmayı aç (Read)")
    def arastirma_getir(kimlik_: str, anahtar: str = Depends(kimlik)) -> dict:
        kullanici, depo_ = kullanici_ve_depo(anahtar)
        kayit = depo_.getir(kullanici, kimlik_)
        if kayit is None:
            raise HTTPException(404, "Araştırma bulunamadı.")
        return kayit

    @app.patch("/arastirmalar/{kimlik_}", tags=["arastirmalar"], summary="Başlık ve notu güncelle (Update)")
    def arastirma_guncelle(kimlik_: str, istek: NotGuncelleme, anahtar: str = Depends(kimlik)) -> dict:
        kullanici, depo_ = kullanici_ve_depo(anahtar)
        alanlar = istek.model_fields_set
        try:
            kayit = depo_.guncelle(kullanici, kimlik_, baslik_temizle(istek.baslik), not_temizle(istek.not_),
                                   baslik_var="baslik" in alanlar, not_var="not_" in alanlar)
        except GecersizGirdi as e:
            raise HTTPException(422, str(e))
        if kayit is None:
            raise HTTPException(404, "Araştırma bulunamadı.")
        return kayit

    @app.delete("/arastirmalar/{kimlik_}", status_code=204, tags=["arastirmalar"], summary="Araştırmayı sil (Delete)")
    def arastirma_sil(kimlik_: str, anahtar: str = Depends(kimlik)) -> Response:
        kullanici, depo_ = kullanici_ve_depo(anahtar)
        if not depo_.sil(kullanici, kimlik_):
            raise HTTPException(404, "Araştırma bulunamadı.")
        return Response(status_code=204)

    # ---- Bilgi grafiği, deneyler, sistem ----
    @app.get("/graf", tags=["graf"], summary="Bilgi grafiği görünümü (düğümler ve ilişkiler)")
    def graf(ara: str = Query(default="", max_length=60), derinlik: int = Query(1, ge=1, le=3),
             sinir: int = Query(80, ge=1, le=200), _: str = Depends(kimlik)) -> dict:
        fn = hazirla()["graf"]
        if fn is None:
            raise HTTPException(501, "Graf görünümü yalnızca mikro servis modunda (AGENT_URL) açıktır.")
        try:
            return fn(ara, derinlik, sinir)
        except Exception as e:
            raise http_hatasi(e) from e

    @app.get("/deneyler", tags=["sistem"], summary="Yapay zeka deneyleri ve karşılaştırma tabloları")
    def deneyler(_: str = Depends(kimlik)) -> dict:
        from src.olcum import deneyler as d
        return d.oku()

    @app.get("/sistem", tags=["sistem"], summary="Telemetri özeti ve proje hedefleri")
    def sistem(saat: int = Query(24, ge=1, le=720), _: str = Depends(kimlik)) -> dict:
        from src.olcum import deneyler as d
        rapor_fn_ = hazirla()["rapor"]
        try:
            telemetri_ = rapor_fn_(saat) if rapor_fn_ else None
        except Exception:  # veritabanı geçici kapalıysa sayfa yine de açılır
            telemetri_ = None
        hazir_fn_ = hazirla()["hazir_fn"]
        try:
            bilesenler = hazir_fn_() if hazir_fn_ else None
        except Exception as e:  # ajana ulaşılamıyorsa sayfa yine açılır, sebep gösterilir
            kod = siniflandir(e)
            bilesenler = {"ajan": {"durum": "hata", "kod": kod, "mesaj": durum_ve_mesaj(kod)[1]}}
        return {"durum": "ok", "saat": saat, "telemetri": telemetri_, "hedefler": d.hedef_ozeti(),
                "bilesenler": bilesenler}

    return app


app = uygulama_olustur()
