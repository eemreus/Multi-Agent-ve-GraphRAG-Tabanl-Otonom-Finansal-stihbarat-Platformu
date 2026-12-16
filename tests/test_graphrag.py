import json

from src.graphrag.pipeline import cevapla, kanit_metni
from src.olcum.run import birlestir, evaluate

SATIR = {"a": "Koç Holding", "bas": "Koç Holding", "rel": "SUBSIDIARY_OF", "son": "Tüpraş",
         "evidence": "Tüpraş, Koç Holding'in bağlı ortaklığıdır.", "source_ids": ["p1"], "conf": 0.9}


def fake_query(cypher, params=None):
    if "normalized_name" in cypher and "RETURN n.id" in cypher:
        return [{"id": "com_1", "name": "Koç Holding"}]
    if "AS sid" in cypher:
        return [{"sid": "p1", "w": 10}]
    return [SATIR]


def test_cevap_ve_atif():
    def gen(p):
        if "varliklar" in p:
            return json.dumps({"varliklar": ["Koç Holding"]})
        return json.dumps({"cevap": "Tüpraş", "atiflar": [{"source_id": "p1", "quote": SATIR["evidence"]}]})
    s = cevapla(fake_query, "Koç Holding'in bağlı ortaklığı hangisidir?", gen)
    assert s.cevap == "Tüpraş" and len(s.atiflar) == 1 and s.atilan_atif == 0 and s.gecikme_ms >= 0


def test_uydurma_atif_elenir():
    def gen(p):
        if "varliklar" in p:
            return json.dumps({"varliklar": ["Koç Holding"]})
        return json.dumps({"cevap": "Tüpraş", "atiflar": [{"source_id": "p1", "quote": "uydurma cümle"},
                                                          {"source_id": "p9", "quote": SATIR["evidence"]}]})
    s = cevapla(fake_query, "Koç Holding?", gen)
    assert s.atiflar == [] and s.atilan_atif == 2


def test_kanit_yoksa():
    s = cevapla(lambda c, p=None: [], "Bilinmeyen Şirket nedir?", lambda p: json.dumps({"varliklar": ["Bilinmeyen Şirket"]}))
    assert s.cevap == "Kanıt yok" and s.kanit_sayisi == 0


def test_bozuk_json_dayanikli():
    s = cevapla(fake_query, "Koç Holding?", lambda p: "bu json değil")
    assert isinstance(s.cevap, str)


def test_model_servisi_hatasi_gizlenmez():
    """Ollama'ya ulaşılamazsa "Kanıt yok" denmemeli, hata yukarı fırlamalı (API 502 verir)."""
    import pytest

    def gen(p):
        if "varliklar" in p:
            return json.dumps({"varliklar": ["Koç Holding"]})
        raise ConnectionError("Ollama'ya ulaşılamadı")
    with pytest.raises(ConnectionError):
        cevapla(fake_query, "Koç Holding'in bağlı ortaklığı hangisidir?", gen)


def test_kanit_metni():
    assert "[p1]" in kanit_metni([SATIR])


def test_birlestir_iki_dosya():
    g = {"questions": [{"id": "Q1", "gold": "Tüpraş", "graph": {"answer": "Tüpraş", "latency_ms": 900, "citations": []}}],
         "sources": {"p1": "x"}}
    v = {"questions": [{"id": "Q1", "vector": {"answer": "Arçelik", "latency_ms": 500}}]}
    t = evaluate(birlestir([g, v]))
    assert "Karşılandı" in t


SAYFA = "Koç Holding hakkında genel bilgi. Tüpraş hissesinin yüzde 51'i Koç Holding'e aittir. Başka bir cümle."


def test_pasaj_graf_ile_bulunur_ve_atif_sayfadan_dogrulanir():
    from src.graphrag.pipeline import pasaj_sec, sayfa_adaylari
    assert sayfa_adaylari(fake_query, ["com_1"]) == ["p1"]
    p = pasaj_sec("Tüpraş hissesinin yüzde kaçı Koç Holding'e aittir?", ["p1"], lambda sid: SAYFA)
    assert p and p[0][0] == "p1"

    def gen(prompt):
        if "varliklar" in prompt:
            return json.dumps({"varliklar": ["Koç Holding"]})
        assert "yüzde 51" in prompt  # pasaj modele gitti
        return json.dumps({"cevap": "%51", "atiflar": [{"source_id": "p1", "quote": "Tüpraş hissesinin yüzde 51'i Koç Holding'e aittir."},
                                                      {"source_id": "p1", "quote": "bu cümle sayfada yok hiç"}]})
    s = cevapla(fake_query, "Tüpraş hissesinin yüzde kaçı Koç Holding'e aittir?", gen, lambda sid: SAYFA)
    assert s.cevap == "%51" and len(s.atiflar) == 1 and s.atilan_atif == 1


def test_iliski_sirala_ilgiliyi_one_alir():
    from src.graphrag.pipeline import iliski_sirala
    a = {**SATIR, "evidence": "Hiç ilgisiz cümle burada.", "bas": "X", "son": "Y", "conf": 0.99}
    b = {**SATIR, "evidence": "Tüpraş hissesinin yüzde 51'i Koç Holding'e aittir."}
    assert iliski_sirala([a, b], "Tüpraş hissesi yüzde kaç?", n=1)[0] is b


def test_sayfa_adaylari_esit_agirlikta_hepsini_alir():
    from src.graphrag.pipeline import sayfa_adaylari

    def q(cypher, params=None):
        return [{"sid": f"p{i}", "w": 10} for i in range(12)] if "RETURN sid, 10" in cypher else []
    assert len(sayfa_adaylari(q, ["x"])) == 12  # eşit ağırlıklı tohum sayfaları kırpılmaz


def test_demo_soru_metni():
    from src.graphrag.sor import soru_metni
    liste = [{"no": "K10", "soru": "Örnek soru?"}]
    assert soru_metni(None, "K10", liste) == "Örnek soru?"
    assert soru_metni("Serbest soru", None, liste) == "Serbest soru"
    import pytest
    with pytest.raises(SystemExit):
        soru_metni(None, "X99", liste)
    with pytest.raises(SystemExit):
        soru_metni(None, None, liste)


def test_derinlik_sinirlanir():
    from src.graphrag.pipeline import SAYFA_KOMSU, derinlik_sinirla, sayfa_komsu_sorgusu
    assert [derinlik_sinirla(x) for x in (0, 1, 2, 3, 9, -4, "3", "x", None)] == [1, 1, 2, 3, 3, 1, 3, 2, 2]
    assert "[*1..2]" in SAYFA_KOMSU                      # varsayılan davranış değişmedi
    assert "[*1..3]" in sayfa_komsu_sorgusu(3)
    assert "[*1..3]" in sayfa_komsu_sorgusu("99")        # sınırın üstü 3'e iner
    assert "DROP" not in sayfa_komsu_sorgusu("1; DROP")  # sayı olmayan girdi sorguya girmez


def test_sayfa_adaylari_derinligi_sorguya_iletir():
    from src.graphrag.pipeline import sayfa_adaylari
    gorulen = []

    def query(q, p):
        gorulen.append(q)
        return [{"sid": "s1", "w": 1}]

    assert sayfa_adaylari(query, ["x"], derinlik=3) == ["s1"]
    assert any("[*1..3]" in q for q in gorulen)


def test_atif_dogrulama_esnek_ama_uydurmayi_yine_eler():
    from src.graphrag.pipeline import alinti_sayfada_mi
    sayfa = "Tüpraş hissesinin yüzde 51'i Koç Holding'e aittir. Şirket 2023 yılında yeni yatırım duyurdu."
    assert alinti_sayfada_mi("TÜPRAŞ hissesinin yüzde 51’i Koç Holding’e aittir", sayfa)       # harf/noktalama farkı
    assert alinti_sayfada_mi("Tüpraş hissesinin yüzde 51'i ... yeni yatırım duyurdu.", sayfa)   # "..." ile kesilmiş
    assert not alinti_sayfada_mi("Tüpraş hissesinin yüzde 80'i Koç Holding'e aittir", sayfa)    # değiştirilmiş rakam
    assert not alinti_sayfada_mi("kısa", sayfa) and not alinti_sayfada_mi("x" * 20, None)


def test_yanlis_sayfa_numarali_dogru_alinti_duzeltilir():
    sayfa = "Tüpraş hissesinin yüzde 51'i Koç Holding'e aittir."

    def gen(prompt):
        if "varliklar" in prompt:
            return json.dumps({"varliklar": ["Koç Holding"]})
        return json.dumps({"cevap": "%51", "atiflar": [{"source_id": "yanlis_id", "quote": "tüpraş hissesinin yüzde 51'i koç holding'e aittir"}]})
    s = cevapla(fake_query, "Tüpraş hissesinin yüzde kaçı Koç Holding'e aittir?", gen, lambda sid: sayfa if sid == "p1" else None)
    # modelin küçük harfli alıntısı değil, sayfadaki birebir metin döner
    assert s.atiflar == [{"source_id": "p1", "quote": "Tüpraş hissesinin yüzde 51'i Koç Holding'e aittir"}] and s.atilan_atif == 0


def test_kabul_edilen_atif_olcum_aracinin_katı_kontrolunu_da_gecer():
    """src.olcum bir alıntıyı yalnızca kaynakta aynen geçiyorsa sayar; gevşek eşleşen atıf da böyle dönmeli."""
    from src.graphrag.pipeline import alinti_bul
    from src.olcum.metrics import Citation, fabricated_citation_rate
    sayfa = "THY, 300 milyon Euro (355 milyon dolar) değerinde dönüştürülebilir borca yatırım yapacak. Gerekli yasal süreçlerin tamamlanmasının ardından pay sahibi olacak."
    for model_alintisi in ("thy 300 milyon euro 355 milyon dolar değerinde dönüştürülebilir borca yatırım yapacak",
                           "THY, 300 milyon Euro ... pay sahibi olacak",
                           "GEREKLİ YASAL SÜREÇLERİN tamamlanmasının ardından"):
        metin = alinti_bul(model_alintisi, sayfa)
        assert metin and metin in sayfa
        assert fabricated_citation_rate([Citation("p1", metin)], {"p1": sayfa}) == 0.0
