"""Hafta 5: üç yapay zeka deneyi ve karşılaştırma tablosu. Sonuç results/deneyler.json dosyasına yazılır,
arayüzdeki "AI deneyleri" ekranı bu dosyayı GET /deneyler ile okur.

  Deney 1  GraphRAG ile vektör RAG (F1, soru türüne göre). Hazır sonuç dosyalarından hesaplanır, model gerekmez.
  Deney 2  Graf derinliği 1 / 2 / 3 (F1 ve süre). Neo4j ve Ollama gerekir (soru başına 3 çalıştırma).
  Deney 3  Önbellek kapalı / açık. Aynı soru iki kez sorulur, ikincisi modele gitmemeli. Neo4j ve Ollama gerekir.

Kullanım (Sıla'nın bilgisayarında, servisler açıkken):
  python -m src.olcum.deneyler --sinir 10      # ilk 10 soruyla deney 2 ve 3'ü çalıştırır (yaklaşık 15-25 dk)
  python -m src.olcum.deneyler --sadece-1      # yalnızca deney 1'i (saniyeler)
Ölçülmemiş deney tablolarda "ölçüm bekliyor" olarak kalır; elle rakam yazılmaz.
"""
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Callable

from .metrics import TARGETS, Citation, f1_gain, fabricated_citation_rate, mean_f1, percentile, token_f1

TURLER = (("tek", "Tek adım"), ("iki", "İki adım"), ("uc", "Üç adım"), ("celiski", "Çelişki"))
CIKTI = Path("results/deneyler.json")


def _ort(x: list[float]) -> float | None:
    return round(sum(x) / len(x), 3) if x else None


def deney1(graphrag: dict, vektor: dict) -> dict:
    """İki sonuç dosyasını soru kimliğine göre birleştirip türlere göre ortalama F1 hesaplar."""
    g = {q["id"]: q for q in graphrag["questions"]}
    v = {q["id"]: q for q in vektor["questions"]}
    f1: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"g": [], "v": []})
    for kimlik in g.keys() & v.keys():
        tur = g[kimlik].get("tur") or v[kimlik].get("tur")
        gold = g[kimlik]["gold"]
        for ad, gorunum in (("g", g[kimlik]["graph"]["answer"]), ("v", v[kimlik]["vector"]["answer"])):
            f1[tur][ad].append(token_f1(gorunum, gold))
            f1["tum"][ad].append(f1[tur][ad][-1])
    satirlar = []
    for kod, ad in (*TURLER, ("tum", "Tümü")):
        if kod in f1:
            gm, vm = _ort(f1[kod]["g"]), _ort(f1[kod]["v"])
            satirlar.append({"tur": ad, "soru": len(f1[kod]["g"]), "graphrag": gm, "vektor": vm,
                             "fark": round(gm - vm, 3), "kazanc_yuzde": round((gm - vm) / vm * 100, 1) if vm else None})
    return {"durum": "olculdu", "satirlar": satirlar}


def hedef_ozeti(klasor: Path = Path("results")) -> dict | None:
    """Proje hedeflerine karşı son ölçüm (src.olcum.run ile aynı hesap). Sonuç dosyaları yoksa None."""
    g, v = Path(klasor) / "graphrag.json", Path(klasor) / "vektor-sonuc.json"
    if not (g.exists() and v.exists()):
        return _puanlardan_ozet(Path(klasor) / "puanlar.csv")
    from .run import birlestir
    veri = birlestir([json.loads(g.read_text(encoding="utf-8")), json.loads(v.read_text(encoding="utf-8"))])
    qs = [q for q in veri["questions"] if "graph" in q and "vector" in q]
    if not qs:
        return None
    golds = [q["gold"] for q in qs]
    gf, vf = mean_f1([q["graph"]["answer"] for q in qs], golds), mean_f1([q["vector"]["answer"] for q in qs], golds)
    kazanc = f1_gain(gf, vf)
    uydurma = fabricated_citation_rate([Citation(**c) for q in qs for c in q["graph"].get("citations", [])],
                                       veri["sources"])
    p95 = percentile([q["graph"]["latency_ms"] for q in qs])
    return {"soru_sayisi": len(qs), "kaynak": "results/graphrag.json ve results/vektor-sonuc.json", "olcutler": [
        {"ad": "Uydurma atıf oranı", "olculen": f"%{uydurma * 100:.1f}".replace(".", ","), "hedef": "< %5",
         "karsilandi": uydurma < TARGETS["fabricated_citation_rate"]},
        {"ad": "F1 farkı (GraphRAG − vektör RAG)", "olculen": f"{'−' if kazanc < 0 else '+'}%{abs(kazanc) * 100:.0f}",
         "hedef": "≥ +%20", "karsilandi": kazanc >= TARGETS["f1_gain"]},
        {"ad": "p95 gecikme", "olculen": f"{p95 / 1000:.1f} sn".replace(".", ","), "hedef": "< 2,5 sn",
         "karsilandi": p95 < TARGETS["p95_latency_ms"]}]}


def _puanlardan_ozet(yol: Path) -> dict | None:
    """Ham sonuç dosyaları bu makinede yoksa, depodaki soru bazlı gerçek ölçüm kaydından (puanlar.csv) özet.
    Atıflar o dosyada olmadığı için uydurma atıf oranı 'ölçülmedi' gösterilir."""
    if not yol.exists():
        return None
    import csv
    with yol.open(encoding="utf-8-sig", newline="") as f:
        satirlar = list(csv.DictReader(f, delimiter=";"))
    if not satirlar:
        return None
    try:
        gf = sum(float(s["f1_graphrag"]) for s in satirlar) / len(satirlar)
        vf = sum(float(s["f1_vektor"]) for s in satirlar) / len(satirlar)
        p95 = percentile([float(s["gecikme_graphrag_ms"]) for s in satirlar])
    except (KeyError, ValueError):
        return None
    kazanc = f1_gain(gf, vf)
    f3 = lambda x: f"{x:.3f}".replace(".", ",")
    return {"soru_sayisi": len(satirlar), "kaynak": "results/puanlar.csv (kayıtlı son ölçüm)", "olcutler": [
        {"ad": "Uydurma atıf oranı", "olculen": "bu dosyada yok", "hedef": "< %5", "karsilandi": None},
        {"ad": "F1 farkı (GraphRAG − vektör RAG)",
         "olculen": f"{'−' if kazanc < 0 else '+'}%{abs(kazanc) * 100:.0f} ({f3(gf)} / {f3(vf)})",
         "hedef": "≥ +%20", "karsilandi": kazanc >= TARGETS["f1_gain"]},
        {"ad": "p95 gecikme", "olculen": f"{p95 / 1000:.1f} sn".replace(".", ","), "hedef": "< 2,5 sn",
         "karsilandi": p95 < TARGETS["p95_latency_ms"]}]}


def deney2(sorular: list[dict], cevapla: Callable, derinlikler=(1, 2, 3)) -> dict:
    """sorular: src.rag.vektor.sorulari_yukle() çıktısı ({"soru", "gold", ...}). cevapla(soru, derinlik=d) -> Sonuc.
    Aynı sorular her derinlikte çalışır; F1 ve ortalama süre yazılır."""
    satirlar = []
    for d in derinlikler:
        f1, ms = [], []
        for s in sorular:
            sonuc = cevapla(s["soru"], derinlik=d)
            f1.append(token_f1(sonuc.cevap, s["gold"]))  # sorulari_yukle() doğru cevabı "gold" anahtarında verir
            ms.append(sonuc.gecikme_ms)
        satirlar.append({"derinlik": d, "soru": len(sorular), "f1": _ort(f1), "ortalama_sn": round(sum(ms) / len(ms) / 1000, 1)})
    return {"durum": "olculdu", "satirlar": satirlar}


def deney3(sorular: list[str], cevapla: Callable, onbellek_olustur: Callable) -> dict:
    """Aynı soruları iki kez sorar. Kapalıyken ikinci tur da modele gider; açıkken yalnızca atıflı (önbelleğe
    alınmış) cevaplar modele gitmez, atıfsız cevaplar bilerek saklanmadığı için yine modele gider."""
    from src.api.servis import SorServisi

    def calistir(onbellek) -> tuple[list[int], int]:
        cagri = [0]

        def sayan(soru, **kw):
            cagri[0] += 1
            return cevapla(soru, **kw)
        servis = SorServisi(sayan, onbellek=onbellek)
        for s in sorular:
            servis.sor(s)
        ilk_tur = cagri[0]
        ikinci = [servis.sor(s)["gecikme_ms"] for s in sorular]
        return ikinci, cagri[0] - ilk_tur

    def ort_sn(x: list[int]) -> float | None:
        return round(sum(x) / len(x) / 1000, 2) if x else None

    k_ms, k_model = calistir(None)
    a_ms, a_model = calistir(onbellek_olustur())
    return {"durum": "olculdu", "satirlar": [
        {"durum": "Önbellek kapalı (ikinci sorgu)", "ortalama_sn": ort_sn(k_ms), "model_cagrisi": k_model},
        {"durum": "Önbellek açık (ikinci sorgu)", "ortalama_sn": ort_sn(a_ms), "model_cagrisi": a_model}]}


BEKLIYOR = {"durum": "bekliyor", "satirlar": []}


def hazir_deney1(klasor: Path = Path("results")) -> dict:
    """results/graphrag.json ve results/vektor-sonuc.json varsa deney 1'i hesaplar, yoksa 'bekliyor' döner."""
    g, v = Path(klasor) / "graphrag.json", Path(klasor) / "vektor-sonuc.json"
    if g.exists() and v.exists():
        return deney1(json.loads(g.read_text(encoding="utf-8")), json.loads(v.read_text(encoding="utf-8")))
    return BEKLIYOR


def oku(yol: Path = CIKTI) -> dict:
    """Kayıtlı deney sonucunu okur; dosya yoksa deney 1 hazır dosyalardan hesaplanır, diğerleri 'bekliyor' kalır.
    Deney 1 her zaman güncel sonuç dosyalarından yeniden hesaplanır (yalnızca saniyeler sürer)."""
    sonuc = {"model": None, "deney1": BEKLIYOR, "deney2": BEKLIYOR, "deney3": BEKLIYOR}
    if Path(yol).exists():
        sonuc.update(json.loads(Path(yol).read_text(encoding="utf-8")))
    taze = hazir_deney1(Path(yol).parent) if Path(yol).parent.exists() else BEKLIYOR
    if taze["durum"] != "bekliyor":  # ham sonuç dosyaları yoksa (ör. başka makine) kayıtlı deney 1 korunur
        sonuc["deney1"] = taze
    sonuc["hata_analizi"] = _hata_analizi(Path(yol).parent)
    return sonuc


def _hata_analizi(klasor: Path) -> dict | None:
    """src.olcum.hata_analizi --json çıktısı (yoksa ya da bozuksa None; sayfa yine açılır)."""
    yol = Path(klasor) / "hata-analizi.json"
    try:
        return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    except (OSError, ValueError):
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hafta 5 yapay zeka deneyleri")
    ap.add_argument("--sinir", type=int, default=10, help="deney 2 ve 3 için ilk kaç soru (varsayılan 10)")
    ap.add_argument("--sadece-1", action="store_true", help="yalnızca deney 1 (model gerekmez)")
    a = ap.parse_args(argv)
    sonuc = {"model": None, "deney1": hazir_deney1(), "deney2": BEKLIYOR, "deney3": BEKLIYOR}
    if not a.sadece_1:
        from src.api.onbellek import BellekOnbellek
        from src.graphrag.kurulum import gercek_cevapla, model_adi
        from src.rag.vektor import sorulari_yukle

        sorular = sorulari_yukle()[: a.sinir]
        cevapla = gercek_cevapla()
        sonuc["model"] = model_adi()
        t0 = time.perf_counter()
        sonuc["deney2"] = deney2(sorular, cevapla)
        sonuc["deney3"] = deney3([s["soru"] for s in sorular], cevapla, lambda: BellekOnbellek())
        sonuc["sure_dk"] = round((time.perf_counter() - t0) / 60, 1)
        sonuc["soru_sayisi"] = len(sorular)
    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    CIKTI.write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Yazıldı: {CIKTI}")
    for ad in ("deney1", "deney2", "deney3"):
        print(ad, sonuc[ad]["durum"], sonuc[ad]["satirlar"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
