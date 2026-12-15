"""Hafta 6: girdi/çıktı doğrulama ve hata yönetimi. Ollama, Neo4j ve Docker gerektirmez."""
import json

import pytest
import requests

from src.api.guvenlik import ApiAnahtarlari, HizSiniri
from src.api.servis import SorServisi
from src.graphrag.pipeline import cevapla, cikti_ayikla, varlik_ayikla
from src.hatalar import KODLAR, durum_ve_mesaj, siniflandir

httpx = pytest.importorskip("httpx")
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from src.agent.main import uygulama_olustur as ajan_uygulamasi  # noqa: E402
from src.api.ajan_istemci import AjanHatasi, AjanIstemcisi, AjanZamanAsimi  # noqa: E402
from src.api.main import uygulama_olustur  # noqa: E402

SATIR = {"a": "Koç Holding", "bas": "Koç Holding", "rel": "SUBSIDIARY_OF", "son": "Tüpraş",
         "evidence": "Tüpraş, Koç Holding'in bağlı ortaklığıdır.", "source_ids": ["p1"], "conf": 0.9}


def sorgu(cypher, params=None):
    if "RETURN n.id" in cypher:
        return [{"id": "com_1", "name": "Koç Holding"}]
    if "AS sid" in cypher:
        return [{"sid": "p1", "w": 10}]
    return [SATIR]


def _adli(ad):
    """neo4j.exceptions.ServiceUnavailable gibi sınıfları adıyla taklit eder (neo4j kurulu olmasa da test çalışır)."""
    return type(ad, (Exception,), {})


# ---------- sınıflandırma ----------

@pytest.mark.parametrize("hata,kod", [
    (requests.exceptions.ConnectionError("x"), "model_servisi_yok"),
    (ConnectionRefusedError(), "model_servisi_yok"),
    (requests.exceptions.ReadTimeout("x"), "model_zaman_asimi"),
    (requests.exceptions.ConnectTimeout("x"), "model_zaman_asimi"),   # hem bağlantı hem zaman aşımı: zaman aşımı kazanır
    (httpx.ReadTimeout("x"), "model_zaman_asimi"),
    (requests.exceptions.HTTPError("500"), "model_hatasi"),
    (_adli("ServiceUnavailable")("x"), "graf_veritabani_yok"),
    (_adli("SessionExpired")("x"), "graf_veritabani_yok"),
    (RuntimeError("x"), "beklenmeyen_hata"),
    (AjanHatasi("m", "model_servisi_yok"), "model_servisi_yok"),
    (AjanZamanAsimi(), "ajan_zaman_asimi"),
])
def test_hata_siniflandirma(hata, kod):
    assert siniflandir(hata) == kod


def test_her_kodun_durumu_ve_mesaji_var():
    for kod in KODLAR:
        durum, mesaj = durum_ve_mesaj(kod)
        assert durum in (500, 502, 503, 504) and mesaj
    assert durum_ve_mesaj("tanimsiz")[0] == 500


# ---------- model çıktısı doğrulama ----------

@pytest.mark.parametrize("ham", ["", "düz metin", "[]", '["a", "b"]', "null", "42", '"cevap"', "{bozuk json",
                                 '{"cevap": null}', '{"cevap": ""}', '{"cevap": {"x": 1}}', None])
def test_bozuk_model_ciktisi_kanit_yoka_duser(ham):
    j = cikti_ayikla(ham)
    assert j == {"cevap": "Kanıt yok", "atiflar": []}


def test_cikti_ayikla_tur_duzeltir():
    j = cikti_ayikla(json.dumps({"cevap": 52.81, "atiflar": ["metin", None, {"source_id": 7, "quote": "q"}, {}]}))
    assert j["cevap"] == "52.81"
    assert j["atiflar"] == [{"source_id": "7", "quote": "q"}, {"source_id": "", "quote": ""}]
    assert cikti_ayikla('{"cevap": "x", "atiflar": "yok"}')["atiflar"] == []   # atıflar liste değilse boş
    assert cikti_ayikla('önce metin {"cevap": "Tüpraş"} sonra')["cevap"] == "Tüpraş"  # JSON gömülü olabilir


def test_varlik_ayikla_dayanikli():
    assert varlik_ayikla('{"varliklar": ["Koç", 5, "", null, {"a": 1}]}') == ["Koç", "5"]
    for ham in ("", "x", "[]", '{"varliklar": "Koç"}', "null", None):
        assert varlik_ayikla(ham) == []


def test_model_cevabi_dizi_olsa_da_cevapla_cokmez():
    """Eskiden model JSON dizisi döndürürse AttributeError ile 500 verirdi."""
    def gen(p):
        return '["a"]' if "varliklar" not in p else '{"varliklar": ["Koç Holding"]}'
    s = cevapla(sorgu, "Koç Holding'in bağlı ortaklığı hangisidir?", gen)
    assert s.cevap == "Kanıt yok" and s.atiflar == []


def test_varlik_adimi_model_hatasini_yutmaz():
    def gen(p):
        raise requests.exceptions.ConnectionError("ollama kapalı")
    with pytest.raises(requests.exceptions.ConnectionError):
        cevapla(sorgu, "Koç Holding'in bağlı ortaklığı hangisidir?", gen)


# ---------- hibrit erişim ----------

def test_hibrit_vektor_sayfasindan_cevap_ve_dogrulanmis_atif():
    """Graf doğru sayfayı bulamasa da (grafta varlık yok) vektör aramasının sayfası aday olur."""
    sayfa = "Genel kurul toplantısı yapıldı. Şirketin sermayesinin %52,81'i Esas Holding A.Ş.'ye aittir. Diğer."
    gorulen = []

    def gen(p):
        gorulen.append(p)
        if "varliklar" in p:
            return json.dumps({"varliklar": []})
        return json.dumps({"cevap": "%52,81", "atiflar": [{"source_id": "v1",
                                                            "quote": "sermayesinin %52,81'i Esas Holding A.Ş.'ye aittir"}]})
    bos = lambda c, p=None: []
    # hibrit kapalı: kanıt yok
    assert cevapla(bos, "Pegasus sermayesinin yüzde kaçı Esas Holding'e aittir?", gen,
                   lambda sid: sayfa if sid == "v1" else None).cevap == "Kanıt yok"
    # hibrit açık: vektörün bulduğu sayfa kullanılır
    s = cevapla(bos, "Pegasus sermayesinin yüzde kaçı Esas Holding'e aittir?", gen,
                lambda sid: sayfa if sid == "v1" else None, ek_sayfalar=lambda soru: ["v1"])
    assert s.cevap == "%52,81" and s.atilan_atif == 0
    assert s.atiflar and s.atiflar[0]["source_id"] == "v1" and s.atiflar[0]["quote"] in sayfa


def test_hibrit_ayni_sayfayi_iki_kez_eklemez():
    sayfalar_goruldu = []

    def sayfa_metni(sid):
        sayfalar_goruldu.append(sid)
        return "Tüpraş Koç Holding bağlı ortaklığıdır."
    cevapla(sorgu, "Koç Holding Tüpraş ortaklığı?", lambda p: json.dumps({"varliklar": ["Koç Holding"], "cevap": "x"}),
            sayfa_metni, ek_sayfalar=lambda soru: ["p1", "p2"])
    assert sorted(set(sayfalar_goruldu)) == ["p1", "p2"]


# ---------- ajan servisi ----------

def ajan(cevapla_fn=None, hazir_fn=None):
    return TestClient(ajan_uygulamasi(cevapla_fn, token="gizli", hazir_fn=hazir_fn))


BASLIK = {"X-Internal-Token": "gizli"}


@pytest.mark.parametrize("hata,durum,kod", [
    (requests.exceptions.ConnectionError("http://host.docker.internal:11434 reddedildi"), 503, "model_servisi_yok"),
    (requests.exceptions.ReadTimeout("x"), 504, "model_zaman_asimi"),
    (_adli("ServiceUnavailable")("bolt://neo4j:7687"), 503, "graf_veritabani_yok"),
    (RuntimeError("parola=gizli"), 500, "beklenmeyen_hata"),
])
def test_ajan_hatayi_kodla_bildirir_ham_metni_sizdirmaz(hata, durum, kod):
    def bozuk(soru, **ek):
        raise hata
    r = ajan(bozuk).post("/cevapla", json={"soru": "geçerli bir soru"}, headers=BASLIK)
    assert r.status_code == durum
    assert r.json()["detail"]["kod"] == kod
    assert "gizli" not in r.text and "11434" not in r.text and "7687" not in r.text


def test_ajan_gecersiz_girdiyi_reddeder():
    c = ajan(lambda soru, **ek: None)
    for govde in ({"soru": "ab"}, {"soru": "x" * 501}, {"soru": "geçerli soru", "derinlik": 0},
                  {"soru": "geçerli soru", "derinlik": 4}, {"soru": "geçerli soru", "yontem": "diger"}, {}):
        assert c.post("/cevapla", json=govde, headers=BASLIK).status_code == 422
    assert c.post("/cevapla", json={"soru": "geçerli soru"}).status_code == 401


def test_ajan_hazir_ucu():
    durum = {"model": {"durum": "ok", "yuklu": True}, "graf": {"durum": "hata", "kod": "graf_veritabani_yok"}}
    c = ajan(hazir_fn=lambda: durum)
    assert c.get("/hazir", headers=BASLIK).json() == durum
    assert c.get("/hazir").status_code == 401


# ---------- istemci: ajanın kodlu hatasını okur ----------

def test_istemci_ajanin_hata_kodunu_tasir():
    def isleyici(istek):
        return httpx.Response(503, json={"detail": {"kod": "model_servisi_yok", "mesaj": "Ollama yok"}})
    http = httpx.Client(base_url="http://ajan", transport=httpx.MockTransport(isleyici))
    with pytest.raises(AjanHatasi) as e:
        AjanIstemcisi("http://ajan", "t", istemci=http)("soru metni")
    assert e.value.kod == "model_servisi_yok" and "Ollama" in str(e.value)


def test_istemci_tanimsiz_kod_ve_bozuk_govde_ajan_yoka_duser():
    for yanit in (httpx.Response(500, text="<html>"), httpx.Response(500, json={"detail": {"kod": "uydurma"}}),
                  httpx.Response(500, json=["liste"])):
        http = httpx.Client(base_url="http://ajan", transport=httpx.MockTransport(lambda i, y=yanit: y))
        with pytest.raises(AjanHatasi) as e:
            AjanIstemcisi("http://ajan", "t", istemci=http)("soru metni")
        assert e.value.kod == "ajan_yok"


# ---------- gateway ----------

def gateway(cevapla_fn, hazir_fn=None):
    return TestClient(uygulama_olustur(SorServisi(cevapla_fn), ApiAnahtarlari(["k"]), HizSiniri(maks=100, pencere_sn=60),
                                       hazir_fn=hazir_fn))


K = {"X-API-Key": "k"}


@pytest.mark.parametrize("hata,durum,kod", [
    (AjanHatasi("m", "model_servisi_yok"), 503, "model_servisi_yok"),
    (AjanHatasi("m", "graf_veritabani_yok"), 503, "graf_veritabani_yok"),
    (AjanHatasi("m"), 502, "ajan_yok"),
    (AjanZamanAsimi(), 504, "ajan_zaman_asimi"),
    (AjanHatasi("m", "model_zaman_asimi"), 504, "model_zaman_asimi"),
    (requests.exceptions.ConnectionError("x"), 503, "model_servisi_yok"),   # tek parça mod: ajan yok, Ollama doğrudan
    (RuntimeError("iç hata ayrıntısı"), 500, "beklenmeyen_hata"),
])
def test_gateway_hatayi_sebebine_gore_cevaplar(hata, durum, kod):
    def bozuk(soru, **ek):
        raise hata
    r = gateway(bozuk).post("/sor", json={"soru": "geçerli bir soru"}, headers=K)
    assert r.status_code == durum
    assert r.headers["X-Hata-Kodu"] == kod
    assert "iç hata ayrıntısı" not in r.text
    assert r.json()["detail"] == durum_ve_mesaj(kod)[1]


def test_gateway_hata_arastirma_kaydetmez():
    def bozuk(soru, **ek):
        raise requests.exceptions.ConnectionError("x")
    c = gateway(bozuk)
    assert c.post("/arastirmalar", json={"soru": "geçerli bir soru"}, headers=K).status_code == 503
    assert c.get("/arastirmalar", headers=K).json() == []      # başarısız soru geçmişe "Kanıt yok" diye girmez


def test_gateway_girdi_dogrulama():
    c = gateway(lambda soru, **ek: None)
    for govde in ({"soru": ""}, {"soru": "ab"}, {"soru": "x" * 501}, {"soru": "   "}, {"soru": "geçerli soru", "derinlik": 9},
                  {"soru": "geçerli soru", "yontem": "x"}, {"soru": 5}, {"soru": None}, {}):
        assert c.post("/sor", json=govde, headers=K).status_code == 422, govde
    assert c.post("/sor", content="json değil", headers={**K, "Content-Type": "application/json"}).status_code == 422


def test_sistem_bilesen_durumu_gosterir():
    durum = {"model": {"durum": "ok", "model": "llama3.1:8b", "yuklu": True}, "graf": {"durum": "ok"}}
    r = gateway(lambda soru, **ek: None, hazir_fn=lambda: durum).get("/sistem", headers=K)
    assert r.status_code == 200 and r.json()["bilesenler"] == durum


def test_sistem_ajana_ulasilamazsa_sebebi_gosterir_sayfa_acilir():
    def hazir():
        raise AjanHatasi("m", "ajan_yok")
    r = gateway(lambda soru, **ek: None, hazir_fn=hazir).get("/sistem", headers=K)
    assert r.status_code == 200
    assert r.json()["bilesenler"]["ajan"]["kod"] == "ajan_yok"


def test_telemetri_sebep_kodunu_yazar():
    olaylar = []

    def bozuk(soru, **ek):
        raise requests.exceptions.ReadTimeout("x")
    with pytest.raises(requests.exceptions.ReadTimeout):
        SorServisi(bozuk, telemetri=olaylar.append).sor("geçerli bir soru")
    assert olaylar[0]["error_code"] == "model_zaman_asimi"


# ---------- hata analizi ve değerlendirme ----------

def test_hata_analizi_gruplama():
    from src.olcum.hata_analizi import grup
    assert grup(1.0, False) == "dogru"
    assert grup(0.6, True) == "kismi"
    assert grup(0.49, False) == "sayfa_yok"
    assert grup(0.0, True) == "sayfa_var_yanlis"


def test_hata_analizi_kayitli_sonuclarla_tutarli():
    """Doküman (docs/15) bu sayılara dayanır: sonuç dosyaları değişirse doküman da güncellenmeli."""
    from src.olcum.hata_analizi import oku, ozet, rapor
    s = oku()
    o = ozet(s)
    assert o["n"] == 40 and sum(o["gruplar"].values()) == 40
    assert round(o["f1_graf"], 3) == 0.443 and round(o["f1_vektor"], 3) == 0.509    # docs/11 ile aynı
    assert (o["sayfa_graf"], o["sayfa_vektor"]) == (14, 37)
    assert "Hata grupları" in rapor(s) and "Ortanca" in rapor(s)


def test_degerlendirme_tek_soru_hatasinda_durmaz_hatayi_kaydeder():
    from src.graphrag.degerlendir import calistir

    def gen(p):
        if "KOTU" in p:
            raise requests.exceptions.ConnectionError("x")
        return json.dumps({"varliklar": ["Koç Holding"], "cevap": "Tüpraş",
                           "atiflar": [{"source_id": "p1", "quote": SATIR["evidence"]}]})
    qs = [{"no": "A", "tur": "tek", "soru": "Koç Holding'in bağlı ortaklığı?", "cevap": "Tüpraş"},
          {"no": "B", "tur": "tek", "soru": "KOTU soru metni Koç Holding?", "cevap": "Tüpraş"}]
    sonuc = calistir(sorgu, gen, qs)["questions"]
    assert sonuc[0]["graph"]["answer"] == "Tüpraş" and "hata" not in sonuc[0]["graph"]
    assert sonuc[1]["graph"]["hata"] == "model_servisi_yok" and sonuc[1]["graph"]["answer"] == ""


def test_atif_kaynak_havuzu_butun_sayfalari_kapsar():
    """Hibrit erişim test setinin dışındaki sayfalara atıf yapabilir; havuz eksikse bunlar yanlışlıkla uydurma sayılır."""
    from pathlib import Path

    from src.graphrag.degerlendir import kaynak_metinleri
    havuz = kaynak_metinleri()
    ham = [p.stem for p in Path("data/ham").rglob("*.txt") if not p.name.startswith("_")]
    if len(ham) <= 40:
        pytest.skip("Ham sayfa metinleri telif nedeniyle repoda yok (yalnızca Sıla'nın bilgisayarında)")
    assert len(havuz) == len(ham) and set(havuz) == set(ham)


def test_hata_analizi_json_ozeti_ve_deneyler_okuma(tmp_path):
    from src.olcum import deneyler, hata_analizi as h
    satirlar = [{"id": "S01", "tur": "tek", "f1_graf": 1.0, "f1_vektor": 0.5, "sayfa_graf": True,
                 "sayfa_vektor": True, "gecikme_ms": 1000.0, "grup": "dogru"},
                {"id": "K01", "tur": "celiski", "f1_graf": 0.1, "f1_vektor": 0.4, "sayfa_graf": False,
                 "sayfa_vektor": True, "gecikme_ms": 70000.0, "grup": "sayfa_yok"}]
    o = h.json_ozeti(satirlar)
    assert o["n"] == 2 and o["gruplar"]["sayfa_yok"] == 1 and o["uzun_gecikme"] == [{"id": "K01", "ms": 70000.0}]
    assert [s["id"] for s in o["sorular"]] == ["S01", "K01"] and len(o["turler"]) == 2
    (tmp_path / "hata-analizi.json").write_text(json.dumps(o), encoding="utf-8")
    assert deneyler.oku(tmp_path / "deneyler.json")["hata_analizi"]["n"] == 2
    (tmp_path / "hata-analizi.json").write_text("{bozuk", encoding="utf-8")
    assert deneyler.oku(tmp_path / "deneyler.json")["hata_analizi"] is None


def test_kayitli_deney1_ham_dosya_yokken_korunur(tmp_path):
    from src.olcum import deneyler
    kayit = {"deney1": {"durum": "olculdu", "satirlar": [{"tur": "x"}]}}
    (tmp_path / "deneyler.json").write_text(json.dumps(kayit), encoding="utf-8")
    assert deneyler.oku(tmp_path / "deneyler.json")["deney1"]["durum"] == "olculdu"
