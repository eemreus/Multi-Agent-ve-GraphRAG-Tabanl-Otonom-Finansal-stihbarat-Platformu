from src.olcum import cevap_analizi as c


def test_pr_ve_sinif():
    p, r = c.pr("Esas Holding A.Ş. şirketin sermayesinin yüzde 52,81'ine sahiptir", "Esas Holding")
    assert r == 1.0 and p < 0.5
    assert c.sinifla(0.3, 1.0, 0.3, False) == "dogru_ama_uzun"
    assert c.sinifla(0.0, 0.0, 0.0, True) == "kanit_yok_dedi"
    assert c.sinifla(1.0, 1.0, 1.0, False) == "dogru"
    assert c.sinifla(0.1, 0.1, 0.1, False) == "yanlis"
    assert c.sinifla(0.5, 0.6, 0.5, False) == "kismi"
    assert c.pr("", "x") == (0.0, 0.0)


def test_satirlar_ozet_rapor():
    graf = {"questions": [
        {"id": "S01", "tur": "tek", "gold": "Esas Holding", "graph": {"answer": "Esas Holding", "latency_ms": 1000}},
        {"id": "S02", "tur": "tek", "gold": "Murat Şeker",
         "graph": {"answer": "Yönetim Kurulu Başkanlığına Murat Şeker atanmıştır diye karar verilmiştir"}},
        {"id": "S03", "tur": "iki", "gold": "yüzde 10", "graph": {"answer": "Kanıt yok", "latency_ms": 9000}}]}
    vektor = {"questions": [{"id": "S01", "vector": {"answer": "Esas Holding"}},
                            {"id": "S02", "vector": {"answer": "Murat Şeker"}},
                            {"id": "S03", "vector": {"answer": "yüzde 10"}}]}
    erisim = {"satirlar": [{"id": "S03", "strateji": "anahtar_graf", "kanit_orani": 1.0},
                           {"id": "S03", "strateji": "vektor_k4", "kanit_orani": 0.0}]}
    s = c.satirlar_olustur(graf, vektor, erisim)
    assert [x["sinif"] for x in s] == ["dogru", "dogru_ama_uzun", "kanit_yok_dedi"]
    o = c.ozet(s)
    assert o["n"] == 3 and o["kanit_yok"] == 1
    assert o["kanit_pasajda_var"] == 1 and o["kanit_pasajda_var_ama_f1_dusuk"] == 1
    assert o["f1_vektor"] == 1.0 and o["f1_graf"] < 1.0
    assert o["ms_graf_p95"] == 9000 and o["en_yavas"][0] == ("S03", 9000)
    r = c.rapor(s)
    assert "dogru_ama_uzun" in r and "S03" in r


def test_csv_yaz(tmp_path):
    import csv
    s = [{"id": "S01", "tur": "tek", "gold": "a", "graf": "b", "vektor": "c", "f1_graf": 0.12345, "f1_vektor": 1.0,
          "kelime_gold": 1, "kelime_graf": 1, "kelime_vektor": 1, "kanit_orani": None, "ms_graf": 5.5, "ms_vektor": None, "sinif": "yanlis"}]
    y = tmp_path / "c.csv"
    c.csv_yaz(s, str(y))
    r = list(csv.DictReader(y.open(encoding="utf-8-sig"), delimiter=";"))
    assert r[0]["id"] == "S01" and r[0]["f1_graf"] == "0.123" and r[0]["kanit_orani"] == ""


def test_cevap_bicimi_iki_istemde_ve_bicimlendirme_calisir():
    from src.cevap_bicimi import BICIM_KURALI
    from src.graphrag.pipeline import CEVAP_PROMPT
    from src.rag.vektor import PROMPT
    assert "{bicim}" not in CEVAP_PROMPT and "{bicim}" not in PROMPT
    assert BICIM_KURALI in CEVAP_PROMPT and BICIM_KURALI in PROMPT
    # Yer tutucular sağlam: JSON örneğindeki çift süslü parantez tek olarak çıkar
    p = CEVAP_PROMPT.format(soru="S?", pasajlar="P", kanitlar="K")
    assert "SORU: S?" in p and '"atiflar"' in p and "{" in p
    assert "SORU: Q" in PROMPT.format(baglam="B", soru="Q")


def test_atif_turet_ve_sade_mod():
    from src.graphrag.pipeline import KANIT_YOK, atif_turet, cevapla
    sayfa = ("Şirketin toplam 500 milyon TL tutarındaki sermayesinin %52,81 oranı Esas Holding A.Ş.'ye aittir. "
             "Başka bir cümle burada yer alır ve alakasızdır.")
    pasajlar = [("p1", sayfa)]
    okuyucu = lambda sid: sayfa
    a = atif_turet("%52,81 Esas Holding", pasajlar, okuyucu)
    assert len(a) == 1 and a[0]["source_id"] == "p1" and "Esas Holding" in a[0]["quote"] and a[0]["quote"] in sayfa
    assert atif_turet("tamamen alakasız yanıt", pasajlar, okuyucu) == []

    def query(q, p):
        return []
    # sade mod: graf kanıtı yok, pasaj var -> düz cevap + türetilmiş atıf
    s = cevapla(query, "Esas pay?", lambda p: "%52,81", okuyucu, 2,
                ek_sayfalar=lambda soru: ["p1"], mod="sade")
    assert s.cevap == "%52,81" and s.atiflar and s.atilan_atif == 0
    s = cevapla(query, "Esas pay?", lambda p: "Bilgi yok.", okuyucu, 2, ek_sayfalar=lambda soru: ["p1"], mod="sade")
    assert s.cevap == KANIT_YOK and s.atiflar == []


def test_duz_cevap_json_formatina_zorlanmaz(monkeypatch):
    from src.graf import extractor
    gonderilen = []

    class R:
        def raise_for_status(self): pass
        def json(self): return {"response": " 52,81 ", "prompt_eval_count": 3, "eval_count": 2}

    monkeypatch.setattr(extractor.requests, "post", lambda url, json, timeout: (gonderilen.append(json), R())[1])
    assert extractor.ollama_generate_duz("p") == ("52,81", 3, 2)
    assert "format" not in gonderilen[0] and gonderilen[0]["options"]["num_predict"] == 150
    extractor.ollama_generate("p")
    assert gonderilen[1]["format"] == "json" and gonderilen[1]["options"]["num_predict"] == 1500


def test_sade_mod_cevabi_ayri_uretici_ile_alir():
    from src.graphrag.pipeline import cevapla
    cagrilar = {"genel": 0, "cevap": 0}

    def genel(p):
        cagrilar["genel"] += 1
        return "{}"

    def cevap(p):
        cagrilar["cevap"] += 1
        return "52,81"
    sayfa = "Sermayenin %52,81 oranı Esas Holding'e aittir ve bu önemlidir."
    s = cevapla(lambda q, p: [], "Esas Holding sermaye oranı nedir?", genel, lambda sid: sayfa, 2, ek_sayfalar=lambda q: ["p1"],
                mod="sade", uret_cevap=cevap)
    assert s.cevap == "52,81" and cagrilar["cevap"] == 1
