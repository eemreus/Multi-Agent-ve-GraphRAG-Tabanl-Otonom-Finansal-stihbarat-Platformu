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
        {"id": "S01", "tur": "tek", "gold": "Esas Holding", "graph": {"answer": "Esas Holding"}},
        {"id": "S02", "tur": "tek", "gold": "Murat Şeker",
         "graph": {"answer": "Yönetim Kurulu Başkanlığına Murat Şeker atanmıştır diye karar verilmiştir"}},
        {"id": "S03", "tur": "iki", "gold": "yüzde 10", "graph": {"answer": "Kanıt yok"}}]}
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
    r = c.rapor(s)
    assert "dogru_ama_uzun" in r and "S03" in r
