"""Hafta 5: araştırma geçmişi (CRUD), güven mührü, derinlik/yöntem seçimi, graf görünümü ve deney tabloları.
Saf Python testleri her yerde çalışır; HTTP uçları için fastapi ve httpx gerekir (yoksa atlanır)."""
import json
from pathlib import Path

import pytest

from src.agent.graf import graf_getir, graf_sorgusu
from src.api.arastirma import (BellekDeposu, GecersizGirdi, PgDeposu, baslik_temizle, not_temizle)
from src.api.onbellek import BellekOnbellek
from src.api.servis import GecersizSoru, SorServisi, guven_etiketi
from src.graphrag.pipeline import Sonuc
from src.olcum import deneyler

ATIF = [{"source_id": "s1", "quote": "alıntı"}]


def yanit(guven="yuksek", atif=ATIF):
    return {"cevap": "300 milyon Euro", "atiflar": atif, "atilan_atif": 0, "kanit_sayisi": 3, "guven": guven,
            "gecikme_ms": 1500, "yontem": "graphrag", "derinlik": 2, "token_sayisi": 100}


# ---- güven mührü ----
def test_guven_etiketi_yalnizca_gercek_sinyallerden_turetilir():
    assert guven_etiketi("Cevap", ATIF, 0) == "yuksek"
    assert guven_etiketi("Cevap", ATIF, 2) == "orta"          # bazı atıflar kaynakta bulunamayıp elendi
    assert guven_etiketi("Cevap", [], 0) == "dusuk"           # cevap var ama doğrulanmış atıf yok
    assert guven_etiketi("Kanıt yok", [], 0) == "kanit_yok"
    assert guven_etiketi("kanıt yok.", ATIF, 0) == "kanit_yok"
    assert guven_etiketi("Cevap", [], 0, yontem="vektor") == "atifsiz"   # vektör RAG atıf üretmez


# ---- servis: derinlik, yöntem, önbellek anahtarı ----
def test_servis_derinlik_ve_yontemi_cevapla_fn_e_iletir():
    gelen = []

    def fn(soru, **ek):
        gelen.append(ek)
        return Sonuc("c", ATIF, 1.0, 1)
    s = SorServisi(fn)
    s.sor("geçerli bir soru")
    s.sor("geçerli bir soru", derinlik=2)                      # varsayılan derinlik ek parametre sayılmaz
    y = s.sor("geçerli bir soru", derinlik=3)
    s.sor("geçerli bir soru", yontem="vektor")
    assert gelen == [{}, {}, {"derinlik": 3}, {"yontem": "vektor"}]
    assert y["derinlik"] == 3 and y["yontem"] == "graphrag"


def test_servis_gecersiz_derinlik_ve_yontem():
    s = SorServisi(lambda soru, **ek: Sonuc("c", ATIF))
    with pytest.raises(GecersizSoru):
        s.sor("geçerli bir soru", derinlik=4)
    with pytest.raises(GecersizSoru):
        s.sor("geçerli bir soru", yontem="baska")


def test_farkli_derinlik_ayri_onbellek_kaydi_kullanir_vektor_saklanmaz():
    cagri = []

    def fn(soru, **ek):
        cagri.append(ek)
        return Sonuc("c", ATIF if not ek.get("yontem") else [], 1.0, 1)
    s = SorServisi(fn, onbellek=BellekOnbellek())
    s.sor("aynı soru burada")
    assert s.sor("aynı soru burada")["onbellek"] is True        # ikinci istek modele gitmedi
    assert s.sor("aynı soru burada", derinlik=3)["onbellek"] is False   # farklı derinlik farklı anahtar
    s.sor("aynı soru burada", yontem="vektor")
    assert s.sor("aynı soru burada", yontem="vektor")["onbellek"] is False  # atıfsız cevap saklanmaz
    assert len(cagri) == 4


def test_servis_token_sayisi_ve_onbellekte_sifir():
    s = SorServisi(lambda soru, **ek: Sonuc("c", ATIF, 1.0, 1, [], 0, 900, 60), onbellek=BellekOnbellek())
    assert s.sor("token sayımı sorusu")["token_sayisi"] == 960
    assert s.sor("token sayımı sorusu")["token_sayisi"] == 0


# ---- CRUD (bellek deposu; PgDeposu aynı sözleşmeyi gerçek PostgreSQL'de uygular) ----
def test_crud_olustur_listele_ac_guncelle_sil():
    d = BellekDeposu()
    a = d.kullanici("anahtar-a")
    k = d.olustur(a, "THY Air Europa'ya ne yatırıyor?", yanit(), "graphrag", 2)
    assert k["guven"] == "yuksek" and k["atif_sayisi"] == 1 and k["yanit"]["cevap"] == "300 milyon Euro"
    assert [x["id"] for x in d.listele(a)] == [k["id"]]
    assert d.getir(a, k["id"])["not"] == ""
    g = d.guncelle(a, k["id"], baslik="Sunum sorusu", baslik_var=True)
    assert g["baslik"] == "Sunum sorusu" and g["not_var"] is False
    g = d.guncelle(a, k["id"], not_="Kaynak 2 haber", not_var=True)
    assert g["baslik"] == "Sunum sorusu" and g["not"] == "Kaynak 2 haber"   # gönderilmeyen alan korunur
    g = d.guncelle(a, k["id"], baslik=None, baslik_var=True)                # boş başlık: sorunun kendisine döner
    assert g["baslik"].startswith("THY")
    assert d.sil(a, k["id"]) is True
    assert d.getir(a, k["id"]) is None and d.listele(a) == [] and d.sil(a, k["id"]) is False


def test_baska_kullanicinin_kaydina_erisilemez():
    d = BellekDeposu()
    a, b = d.kullanici("anahtar-a"), d.kullanici("anahtar-b")
    k = d.olustur(a, "gizli bir soru", yanit(), "graphrag", 2)
    assert d.listele(b) == [] and d.getir(b, k["id"]) is None
    assert d.guncelle(b, k["id"], baslik="x", baslik_var=True) is None and d.sil(b, k["id"]) is False
    assert d.getir(a, k["id"]) is not None


def test_liste_arama_ve_yeniden_eskiye_siralama():
    from datetime import datetime, timedelta, timezone
    t = [datetime(2026, 12, 1, tzinfo=timezone.utc)]

    def saat():
        t[0] += timedelta(minutes=1)
        return t[0]
    d = BellekDeposu(saat=saat)
    a = d.kullanici("a")
    for soru in ("Pegasus sermayesi", "THY Air Europa", "Koç Holding yatırım"):
        d.olustur(a, soru, yanit(), "graphrag", 2)
    assert [x["soru"] for x in d.listele(a)] == ["Koç Holding yatırım", "THY Air Europa", "Pegasus sermayesi"]
    assert [x["soru"] for x in d.listele(a, ara="air europa")] == ["THY Air Europa"]
    assert len(d.listele(a, sinir=2)) == 2 and len(d.listele(a, sinir=2, atla=2)) == 1


def test_baslik_ve_not_dogrulama():
    assert baslik_temizle("  Sunum   sorusu ") == "Sunum sorusu" and baslik_temizle("   ") is None
    assert not_temizle("  ") is None and not_temizle(" not ") == "not"
    with pytest.raises(GecersizGirdi):
        baslik_temizle("x" * 201)
    with pytest.raises(GecersizGirdi):
        not_temizle("x" * 2001)


class SahtePg:
    """PgDeposu'nun SQL'e yalnızca bağlı parametre verdiğini ve kullanıcıyı her sorguya bağladığını denetler."""

    def __init__(self):
        self.cagrilar = []

    def yaz(self, sql, params):
        self.cagrilar.append((sql, params))
        return []

    sorgula = yaz


def test_pg_deposu_parametre_baglar_ve_gecersiz_kimligi_sorguya_gondermez():
    pg = SahtePg()
    d = PgDeposu(pg)
    assert d.getir("kul", "bozuk-id") is None and d.guncelle("kul", "bozuk", baslik="x") is None
    assert d.sil("kul", "' OR 1=1 --") is False
    assert pg.cagrilar == []                                      # geçersiz uuid veritabanına hiç gitmedi
    kul = "11111111-2222-4333-8444-555555555555"
    d.listele(kul, ara="100%_x")
    sql, params = pg.cagrilar[0]
    assert kul not in sql and params["kullanici"] == kul           # değer SQL metnine gömülmez, bağlanır
    assert params["kalip"] == "%100\\%\\_x%"                      # LIKE joker karakterleri kaçırıldı
    kimlik = "2b1f6c84-3d5e-4b5e-9a39-0d2b0b1d0a11"
    d.sil("kul", kimlik)
    assert "user_id = CAST(:kullanici AS uuid)" in pg.cagrilar[-1][0]   # sahiplik her yazmada kontrol edilir


# ---- bilgi grafiği ----
def test_graf_sorgusu_derinligi_siniflar():
    assert "[*1..3]" in graf_sorgusu("pegasus", 99) and "[*1..1]" in graf_sorgusu("pegasus", -5)
    assert "[*" not in graf_sorgusu("", 3)                        # arama yoksa en güvenilir ilişkiler


def test_graf_getir_dugum_ve_iliskileri_birlestirir():
    satirlar = [{"aid": "c1", "ad": "Pegasus", "atur": "Company", "rel": "OWNED_BY", "bid": "c2",
                 "bad": "Esas Holding", "btur": "Company", "guven": 0.9, "kaynaklar": ["p1"], "kanit": "x" * 500},
                {"aid": "c1", "ad": "Pegasus", "atur": "Company", "rel": "CEO_OF", "bid": "p1", "bad": "Kişi",
                 "btur": "Person", "guven": None, "kaynaklar": None, "kanit": None}]
    gorulen = {}

    def query(cypher, params):
        gorulen.update(params)
        return satirlar
    g = graf_getir(query, "  PEGASUS ", 2, 9999)
    assert gorulen == {"ara": "pegasus", "sinir": 200}            # arama normalleşir, sınır tavana çekilir
    assert {d["id"] for d in g["dugumler"]} == {"c1", "c2", "p1"} and len(g["iliskiler"]) == 2
    assert len(g["iliskiler"][0]["kanit"]) == 300 and g["iliskiler"][1]["sayfalar"] == []


# ---- deneyler ----
def test_deney1_turlere_gore_f1_hesaplar():
    g = {"questions": [{"id": "1", "tur": "tek", "gold": "Esas Holding", "graph": {"answer": "Esas Holding"}},
                       {"id": "2", "tur": "iki", "gold": "Koç Holding", "graph": {"answer": "Sabancı"}}]}
    v = {"questions": [{"id": "1", "tur": "tek", "gold": "Esas Holding", "vector": {"answer": "Esas"}},
                       {"id": "2", "tur": "iki", "gold": "Koç Holding", "vector": {"answer": "Koç Holding"}}]}
    s = {r["tur"]: r for r in deneyler.deney1(g, v)["satirlar"]}
    assert s["Tek adım"]["graphrag"] == 1.0 and s["Tek adım"]["vektor"] < 1.0
    assert s["İki adım"]["graphrag"] == 0.0 and s["İki adım"]["vektor"] == 1.0
    assert s["Tümü"]["soru"] == 2 and s["Tümü"]["fark"] == round(s["Tümü"]["graphrag"] - s["Tümü"]["vektor"], 3)


def test_deney2_ve_deney3_sahte_hatla_calisir():
    def cevapla(soru, derinlik=2, **ek):
        return Sonuc("Esas Holding", ATIF, 1000.0 * derinlik)
    sorular = [{"soru": "soru bir", "gold": "Esas Holding"}, {"soru": "soru iki", "gold": "Koç"}]
    d2 = deneyler.deney2(sorular, cevapla)
    assert [r["derinlik"] for r in d2["satirlar"]] == [1, 2, 3] and d2["satirlar"][2]["ortalama_sn"] == 3.0
    d3 = deneyler.deney3(["soru bir", "soru iki"], cevapla, lambda: BellekOnbellek())
    kapali, acik = d3["satirlar"]
    assert kapali["model_cagrisi"] == 2 and acik["model_cagrisi"] == 0   # açıkken ikinci tur modele gitmedi


def test_deneyler_oku_dosya_yokken_bekliyor(tmp_path):
    s = deneyler.oku(tmp_path / "deneyler.json")
    assert s["deney2"]["durum"] == "bekliyor" and s["deney3"]["durum"] == "bekliyor"
    (tmp_path / "deneyler.json").write_text(json.dumps({"deney2": {"durum": "olculdu", "satirlar": [1]}}))
    assert deneyler.oku(tmp_path / "deneyler.json")["deney2"]["satirlar"] == [1]


def test_hedef_ozeti_gercek_sonuc_dosyalarindan():
    if not Path("results/graphrag.json").exists():
        pytest.skip("results/graphrag.json yok")
    ozet = deneyler.hedef_ozeti()
    adlar = {o["ad"]: o for o in ozet["olcutler"]}
    assert adlar["Uydurma atıf oranı"]["karsilandi"] is True
    assert adlar["F1 farkı (GraphRAG − vektör RAG)"]["olculen"] == "−%13"


def test_hedef_ozeti_ham_sonuc_yoksa_puan_kaydindan(tmp_path):
    assert deneyler.hedef_ozeti(tmp_path) is None
    (tmp_path / "puanlar.csv").write_text("id;tur;f1_graphrag;f1_vektor;gecikme_graphrag_ms\n"
                                          "S01;tek;0.4;0.5;3000\nS02;tek;0.6;0.5;1000\n", encoding="utf-8-sig")
    ozet = deneyler.hedef_ozeti(tmp_path)
    adlar = {o["ad"]: o for o in ozet["olcutler"]}
    assert ozet["soru_sayisi"] == 2 and "puanlar.csv" in ozet["kaynak"]
    assert adlar["Uydurma atıf oranı"]["karsilandi"] is None        # o dosyada atıf yok: ölçülmüş gibi gösterilmez
    assert adlar["p95 gecikme"]["olculen"] == "3,0 sn" and adlar["p95 gecikme"]["karsilandi"] is False


# ---- HTTP uçları ----
def _istemci(**kw):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from src.api.guvenlik import ApiAnahtarlari, HizSiniri
    from src.api.main import uygulama_olustur
    servis = SorServisi(lambda soru, **ek: Sonuc("300 milyon Euro", ATIF, 5.0, 3, [], 0, 100, 10))
    app = uygulama_olustur(servis, ApiAnahtarlari(["a", "b"]), HizSiniri(maks=100, pencere_sn=60),
                           depo=BellekDeposu(), **kw)
    return TestClient(app)


def test_http_crud_akisi_ve_sahiplik():
    c = _istemci()
    ha, hb = {"X-API-Key": "a"}, {"X-API-Key": "b"}
    assert c.get("/arastirmalar").status_code == 401
    k = c.post("/arastirmalar", json={"soru": "THY Air Europa'ya ne yatırıyor?", "derinlik": 3}, headers=ha)
    assert k.status_code == 201 and k.json()["guven"] == "yuksek" and k.json()["derinlik"] == 3
    kimlik = k.json()["id"]
    assert [x["id"] for x in c.get("/arastirmalar", headers=ha).json()] == [kimlik]
    assert c.get("/arastirmalar", headers=hb).json() == []
    assert c.get(f"/arastirmalar/{kimlik}", headers=hb).status_code == 404
    p = c.patch(f"/arastirmalar/{kimlik}", json={"not": "Sunumda göster", "baslik": "THY"}, headers=ha)
    assert p.status_code == 200 and p.json()["not"] == "Sunumda göster" and p.json()["baslik"] == "THY"
    p = c.patch(f"/arastirmalar/{kimlik}", json={"not": ""}, headers=ha)     # yalnızca not temizlenir
    assert p.json()["not"] == "" and p.json()["baslik"] == "THY"
    assert c.patch(f"/arastirmalar/{kimlik}", json={"not": "x" * 3000}, headers=ha).status_code == 422
    assert c.delete(f"/arastirmalar/{kimlik}", headers=hb).status_code == 404
    assert c.delete(f"/arastirmalar/{kimlik}", headers=ha).status_code == 204
    assert c.get(f"/arastirmalar/{kimlik}", headers=ha).status_code == 404


def test_http_gecersiz_girdiler_ve_giris():
    c = _istemci()
    h = {"X-API-Key": "a"}
    assert c.get("/giris", headers=h).status_code == 200 and c.get("/giris", headers={"X-API-Key": "yanlis"}).status_code == 401
    assert c.post("/arastirmalar", json={"soru": "ab"}, headers=h).status_code == 422
    assert c.post("/sor", json={"soru": "geçerli bir soru", "derinlik": 9}, headers=h).status_code == 422
    assert c.post("/sor", json={"soru": "geçerli bir soru", "yontem": "x"}, headers=h).status_code == 422
    assert c.get("/arastirmalar/bozuk-id", headers=h).status_code == 404
    y = c.post("/sor", json={"soru": "geçerli bir soru"}, headers=h).json()
    assert y["cevap"] == "300 milyon Euro" and y["guven"] == "yuksek" and y["token_sayisi"] == 110


def test_http_graf_deneyler_ve_sistem():
    c = _istemci(graf_fn=lambda ara, derinlik, sinir: {"dugumler": [], "iliskiler": [], "ara": ara},
                 rapor_fn=lambda saat: {"p95_ms": 1.0, "saat": saat})
    h = {"X-API-Key": "a"}
    assert c.get("/graf?ara=pegasus&derinlik=2", headers=h).json()["ara"] == "pegasus"
    assert c.get("/graf?derinlik=7", headers=h).status_code == 422
    assert c.get("/deneyler", headers=h).json()["deney1"]["durum"] in ("olculdu", "bekliyor")
    s = c.get("/sistem?saat=6", headers=h).json()
    assert s["telemetri"] == {"p95_ms": 1.0, "saat": 6} and "hedefler" in s
    assert _istemci().get("/graf", headers=h).status_code == 501        # graf_fn yoksa açıkça söyler


def test_deney2_gercek_soru_dosyasiyla_calisir():
    """Hafta 5'te test elle yazılmış sözlükle çalıştığı için deney 2'nin gerçek soru biçimini ("gold") bozuk
    kullandığı fark edilmedi (KeyError: 'cevap'). Gerçek yükleyiciyle denenir."""
    from src.graphrag.pipeline import Sonuc
    from src.olcum import deneyler
    from src.rag.vektor import sorulari_yukle

    sorular = sorulari_yukle()[:2]
    assert sorular and "gold" in sorular[0]
    d2 = deneyler.deney2(sorular, lambda soru, derinlik=2: Sonuc(sorular[0]["gold"], [], 10.0, 1), derinlikler=(1, 2))
    assert [r["derinlik"] for r in d2["satirlar"]] == [1, 2] and d2["satirlar"][0]["f1"] is not None
