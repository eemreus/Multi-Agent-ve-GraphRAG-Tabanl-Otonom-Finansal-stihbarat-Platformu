"""Sayfa indirme, .env okuma ve otomatik deneyin seçim/yazma adımları."""
import csv
import json
import os
import zipfile

import pytest

from src import ortam
from src.olcum import otomatik
from src.toplama import indir


def test_env_dosyasi_tanimli_degerin_ustune_yazmaz(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('\ufeffA_DENEME=1\n# yorum\nB_DENEME="iki"\n', encoding="utf-8")
    monkeypatch.setenv("A_DENEME", "onceki")
    monkeypatch.delenv("B_DENEME", raising=False)
    ortam.env_yukle(f)
    assert os.environ["A_DENEME"] == "onceki" and os.environ["B_DENEME"] == "iki"
    monkeypatch.delenv("B_DENEME")


def test_parola_yoksa_acik_hata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="NEO4J_PASSWORD"):
        ortam.neo4j_ayarlari()


def test_zipten_yalnizca_beklenen_yollar_acilir(tmp_path):
    z = tmp_path / "v.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("veri/data/ham/KCHOL/aaaaaaaaaaaa.txt", "metin")
        f.writestr("../../kotu.txt", "x")
        f.writestr("KCHOL/../../bbbbbbbbbbbb.txt", "x")
    ham = tmp_path / "ham"
    assert indir.zipten(z, ham) == 1
    assert [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.txt")] == ["ham/KCHOL/aaaaaaaaaaaa.txt"]


def test_indirme_metin_ozetini_karsilastirir(tmp_path):
    ham = tmp_path / "KCHOL"
    ham.mkdir()
    metin = "cümle " * 200
    for ad, ozet in (("aaaaaaaaaaaa", indir.ozet(metin)), ("bbbbbbbbbbbb", "baska"), ("cccccccccccc", "x")):
        (ham / f"{ad}.json").write_text(json.dumps({"url": f"https://ornek.test/{ad}", "metin_sha256": ozet}))
    s = indir.indir(tmp_path, cek=lambda u: ("bulunamadi", None) if u.endswith("c" * 12) else ("ok", b"x"),
                    cikar=lambda h, u: metin, bekleme=0)
    assert (s["ayni"], s["degismis"], s["alinamadi"]) == (["a" * 12], ["b" * 12], ["c" * 12])
    assert not (ham / "cccccccccccc.txt").exists()


def test_bolme_her_turden_iki_yariya():
    s = [{"id": i, "tur": t} for i, t in enumerate(["tek"] * 4 + ["iki"] * 2)]
    g, a = otomatik.bol(s)
    assert [x["id"] for x in g] == [0, 2, 4] and [x["id"] for x in a] == [1, 3, 5]


def test_secim_f1_sonra_hiz():
    d = lambda ad, f1, p95: {"ad": ad, "ozet": {"f1": f1, "p95": p95}}
    assert otomatik.en_iyi([d("yavas", 0.71, 9000), d("hizli", 0.70, 3000), d("kotu", 0.5, 100)])["ad"] == "hizli"
    assert otomatik.hedefte({"f1": 0.75, "p95": 2000}, 0.6) and not otomatik.hedefte({"f1": 0.75, "p95": 2000}, 0.7)


def test_sonuc_dosyalari_ve_arayuz_ozetleri(tmp_path):
    from src.olcum import deneyler
    soru_csv = tmp_path / "sorular.csv"
    with soru_csv.open("w", encoding="utf-8-sig", newline="") as f:
        y = csv.writer(f, delimiter=";")
        y.writerow(["no", "tur", "soru", "cevap", "kanit_1", "kaynak_1", "kanit_2", "kaynak_2", "kanit_3", "kaynak_3"])
        y.writerow(["S01", "tek", "Kim?", "Ali", "Ali geldi.", "a", "", "", "", ""])
    sorular = otomatik.sorulari_oku(soru_csv)
    graf = [{"id": "S01", "tur": "tek", "gold": "Ali",
             "graph": {"answer": "Ali", "latency_ms": 1000, "citations": [{"source_id": "a", "quote": "Ali geldi."}]}}]
    vek = [{"id": "S01", "tur": "tek", "gold": "Ali",
            "vector": {"answer": "Veli", "latency_ms": 900, "citations": [], "retrieved": ["a"]}}]
    otomatik.sonuclari_yaz(tmp_path, sorular, graf, vek, {"a": "Ali geldi."}, soru_csv)
    o = {x["ad"]: x for x in deneyler.hedef_ozeti(tmp_path)["olcutler"]}
    assert all(x["karsilandi"] for x in o.values())
    assert deneyler.hazir_deney1(tmp_path)["durum"] == "olculdu"
    assert json.loads((tmp_path / "hata-analizi.json").read_text(encoding="utf-8"))["n"] == 1
