"""Erişim ölçümü ve gömme tabanlı pasaj seçimi (sahte gömmelerle; Ollama gerekmez)."""
from src.graphrag import kurulum
from src.graphrag.pipeline import pasaj_sec_gomme
from src.olcum import erisim
from src.rag.vektor import Indeks, Parca

SAYFALAR = {"A": "kediler süt içer", "B": "sermayenin yüzde elli ikisi holdinge aittir", "C": "hava bugün güneşli"}


def sahte_gomme(metinler):
    anahtarlar = ["süt", "sermaye", "güneş"]
    return [[1.0 if a in m.lower() else 0.0 for a in anahtarlar] + [0.01] for m in metinler]


def indeks():
    parcalar = [Parca(sid, 0, t) for sid, t in SAYFALAR.items()]
    return Indeks(parcalar, [__import__("src.rag.vektor", fromlist=["_normalle"])._normalle(v)
                             for v in sahte_gomme([p.text for p in parcalar])], sahte_gomme)


def test_ara_sayfa_filtresi_ve_gomme_pasaj_secimi():
    ix = indeks()
    assert ix.ara("sermaye ne kadar", 1)[0].source_id == "B"
    # B aday değilse B döndürülmez
    assert {p.source_id for p in ix.ara("sermaye ne kadar", 3, sayfalar=["A", "C"])} == {"A", "C"}
    assert pasaj_sec_gomme("sermaye?", ["A", "B"], ix.ara, n=1) == [("B", SAYFALAR["B"])]
    assert pasaj_sec_gomme("sermaye?", [], ix.ara) == []


def test_olc_sayfa_ve_kanit_orani():
    p = [("B", "sermayenin yüzde elli ikisi holdinge aittir")]
    m = erisim.olc(p, ["B"], ["yüzde elli ikisi holdinge aittir"])
    assert m == {"sayfa_herhangi": True, "sayfa_hepsi": True, "kanit_orani": 1.0}
    m = erisim.olc(p, ["B", "Z"], ["holdinge ait başka bir cümle"])
    assert m["sayfa_herhangi"] and not m["sayfa_hepsi"] and 0 < m["kanit_orani"] < 1
    assert erisim.olc([], ["B"], ["x"]) == {"sayfa_herhangi": False, "sayfa_hepsi": False, "kanit_orani": 0.0}


def test_calistir_ozet_ve_graf_hatasi_olcumu_durdurmaz():
    ix = indeks()
    okuyucu = lambda sid: SAYFALAR.get(sid)
    sorular = [{"id": "S01", "soru": "sermaye?"}, {"id": "S02", "soru": "süt?"}]
    kanit = {"S01": {"tur": "tek", "kaynaklar": ["B"], "kanitlar": ["yüzde elli ikisi"]},
             "S02": {"tur": "tek", "kaynaklar": ["A"], "kanitlar": ["kediler süt içer"]}}

    def graf(soru):
        if soru == "süt?":
            raise RuntimeError("graf kapalı")
        return ["A", "C"]  # S01 için graf yanlış sayfaları buluyor

    s = erisim.calistir(sorular, kanit, graf, ix, okuyucu)
    o = erisim.ozet(s)
    assert set(o) == set(erisim.STRATEJILER)
    assert o["anahtar_graf"]["sayfa_hepsi"] == 0          # graf B'yi bulamadı, S02'de graf çöktü
    assert o["gomme_birlesik"]["sayfa_hepsi"] == 2        # vektör sayfaları eklenince ikisi de kurtuldu
    assert o["vektor_k4"]["sayfa_hepsi"] == 2
    assert "| gomme_birlesik | 2 | 2 | 2 |" in erisim.rapor(o)


def test_kanitlari_yukle_gercek_dosya():
    k = erisim.kanitlari_yukle()
    assert len(k) == 40 and k["S01"]["kaynaklar"] == ["e4d6741008a8"] and k["S01"]["kanitlar"]


def test_gomme_bayragi_etikete_yansir(monkeypatch):
    monkeypatch.setenv("GRAPHRAG_PASAJ", "gomme")
    assert kurulum.gomme_pasaj_acik_mi() and kurulum.hat_etiketi().endswith(":gomme")
    monkeypatch.setenv("GRAPHRAG_PASAJ", "anahtar")
    assert not kurulum.gomme_pasaj_acik_mi() and ":gomme" not in kurulum.hat_etiketi()
