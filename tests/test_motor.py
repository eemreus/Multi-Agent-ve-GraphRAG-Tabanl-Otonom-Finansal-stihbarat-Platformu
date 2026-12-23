"""v2 motoru: arama, cümle numaralı atıf, çelişki uyarısı, hata toleransı. Uydurma (kurgu) örnek verilerle,
Ollama ve Neo4j olmadan."""
import json

from src.graphrag import celiski
from src.graphrag.bellek_graf import BellekGraf
from src.graphrag.korpus import Sayfa, parcala
from src.graphrag.metin import BM25, cumleler, sozcukler
from src.graphrag.motor import Ayar, Motor, cevap_ayikla
from src.graphrag.pipeline import KANIT_YOK

A = ("Deneme Holding A.Ş. yönetim kurulu başkanlığına Ayşe Örnek atandı. "
     "Deneme Holding'in yatırım tutarı 2,7 milyar dolar oldu.")
B = "Ayşe Örnek daha önce Kurgu Bankası genel müdürü olarak görev yaptı."
C = "Deneme Holding'in yatırım tutarı 3,1 milyar dolar olarak açıklandı."


def _sayfalar():
    return {sid: Sayfa(sid, metin, f"Başlık {sid}", f"https://ornek.test/{sid}", "ornek.test",
                       "2026-01-02T10:00:00+00:00", "haber") for sid, metin in (("a", A), ("b", B), ("c", C))}


def _graf():
    g = BellekGraf()
    g.kenar_ekle("Ayşe Örnek", "MANAGES", "Deneme Holding A.Ş.", "Ayşe Örnek atandı", ["a"])
    g.kenar_ekle("Ayşe Örnek", "MANAGES", "Kurgu Bankası", "genel müdürü", ["b"])
    return g


def _sahte_gom(metinler):
    anahtar = ("holding", "banka", "yatırım", "atandı")
    return [[1.0] + [float(a in m.lower()) for a in anahtar] for m in metinler]


def _motor(uret, **ayar):
    return Motor(_sayfalar(), _graf(), Ayar(**ayar), gom=_sahte_gom, uret=uret, onbellek=None)


def _no(istem, parca):
    """İstemde verilen metni içeren cümlenin numarası."""
    for satir in istem.splitlines():
        if parca in satir and satir.startswith("["):
            return int(satir[1:satir.index("]")])
    raise AssertionError(parca)


def test_cumle_bolme_kaynagi_aynen_korur():
    metin = "A.Ş. kuruldu. Prof. Dr. X geldi.\nSatır iki 1.250,5 TL"
    parcalar = [metin[b:s] for b, s in cumleler(metin)]
    assert parcalar == ["A.Ş. kuruldu.", "Prof. Dr. X geldi.", "Satır iki 1.250,5 TL"]
    assert all(c in metin for p in parcala({"x": Sayfa("x", metin)}) for c in p.cumle)


def test_turkce_ekler_ve_bm25():
    assert sozcukler("Pegasus'un sermayesi") == sozcukler("Pegasus sermaye")
    ix = BM25([sozcukler("elma armut"), sozcukler("yatırım tutarı açıklandı")])
    assert ix.sirala(sozcukler("yatırımın tutarı kaç?"))[0] == 1


def test_varlik_baglama_takma_ad_ve_ek():
    g = BellekGraf()
    g.varlik_ekle("Türk Hava Yolları", takma=["THY"])
    g.varlik_ekle("Pegasus", takma=["PGSUS"])
    assert g.bagla("THY'nin yatırımı") == g.bagla("Türk Hava Yollarının yatırımı") != []
    assert g.bagla("Pegasusun sermayesi") == g.bagla("PGSUS") != []
    assert g.bagla("hava durumu") == []


def test_iki_adimli_soruda_ikinci_sayfa_bulunur_ve_atif_birebir():
    def uret(istem):
        return json.dumps({"cevap": "Kurgu Bankası", "dayanak": [_no(istem, "genel müdürü")]}), 100, 10
    s = _motor(uret, k=4).cevapla("Deneme Holding yönetim kurulu başkanlığına atanan kişi daha önce nerede çalıştı?")
    assert "b" in s.kaynaklar and s.cevap == "Kurgu Bankası" and s.atilan_atif == 0
    assert s.atiflar[0]["quote"] == B and s.atiflar[0]["url"] == "https://ornek.test/b"
    assert s.atiflar[0]["erisim_tarihi"].startswith("2026-01-02") and (s.tokens_in, s.tokens_out) == (100, 10)


def test_olmayan_cumle_numarasi_atif_olmaz_destek_cumlesi_isaretli_eklenir():
    s = _motor(lambda p: (json.dumps({"cevap": "Ayşe Örnek", "dayanak": [999]}), 1, 1)).cevapla("Başkan kim?")
    assert s.atilan_atif == 1 and s.atiflar and all(a["otomatik"] for a in s.atiflar)
    assert all("Ayşe Örnek" in a["quote"] for a in s.atiflar)


def test_celiski_ve_uydurma_sayi_uyarisi():
    def uret(istem):
        return json.dumps({"cevap": "Evet: 2,7 milyar dolar; 3,1 milyar dolar",
                           "dayanak": [_no(istem, "2,7 milyar"), _no(istem, "3,1 milyar")]}), 1, 1
    s = _motor(uret).cevapla("Deneme Holding yatırım tutarında kaynaklar çelişiyor mu?")
    u = next(u for u in s.uyarilar if u["tur"] == "celiski")
    assert {o["source_id"] for o in u["ornekler"]} == {"a", "c"} and u["ornekler"][0]["url"]
    s = _motor(lambda p: (json.dumps({"cevap": "9,9 milyar dolar", "dayanak": [1]}), 1, 1)).cevapla("Yatırım tutarı?")
    assert any(u["tur"] == "dogrulanamayan" and "9.9" in u["mesaj"] for u in s.uyarilar)


def test_ayni_deger_celiski_sayilmaz():
    c = [("a", "Deneme Holding yatırım tutarı 2,7 milyar dolar oldu."),
         ("b", "Deneme Holding yatırım tutarı 2.700 milyon dolar oldu.")]
    assert celiski.celiskiler("Deneme Holding yatırım tutarı?", "2,7 milyar dolar", c) == []


def test_gomme_cokerse_sozcuk_aramasiyla_devam_eder():
    def bozuk(_):
        raise ConnectionError("kapalı")
    m = Motor(_sayfalar(), _graf(), Ayar(), gom=bozuk,
              uret=lambda p: (json.dumps({"cevap": "Ayşe Örnek", "dayanak": [_no(p, "atandı")]}), 1, 1),
              onbellek=None)
    s = m.cevapla("Deneme Holding başkanlığına kim atandı?")
    assert s.atiflar and any(u["tur"] == "kismi_calisma" for u in s.uyarilar)


def test_bozuk_model_ciktisi_kanit_yok():
    for ham in ("", "evet", '{"cevap": ""}', '{"cevap": "Kanıt yok."}', "[1,2]"):
        assert cevap_ayikla(ham)[0] == KANIT_YOK
    assert cevap_ayikla('{"cevap": ["X", "Y"], "dayanak": ["[2]", 3]}') == ("X; Y", [2, 3])
    s = _motor(lambda p: ("bozuk", 1, 1)).cevapla("Başkan kim?")
    assert s.cevap == KANIT_YOK and s.atiflar == [] and s.uyarilar == []


def test_ayar_sirasi_dosya_sonra_ortam(tmp_path, monkeypatch):
    yol = tmp_path / "ayar.json"
    yol.write_text(json.dumps({"k": 9, "model": "dosya-modeli", "bilinmeyen": 1}))
    monkeypatch.setenv("OLLAMA_MODEL", "")
    assert Ayar.yukle(yol).k == 9 and Ayar.yukle(yol).model == "dosya-modeli"
    monkeypatch.setenv("OLLAMA_MODEL", "ortam-modeli")
    assert Ayar.yukle(yol).model == "ortam-modeli" and Ayar.yukle(yol).etiket() != Ayar().etiket()
