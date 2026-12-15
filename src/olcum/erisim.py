"""Erişim (retrieval) ölçümü: cevap üreten model ÇALIŞMADAN, doğru kanıt modele giden pasajlarda var mı?

Hata analizi (docs/15) F1 açığının ana sebebini erişimde gösterdi (vektör RAG doğru sayfayı 37/40, GraphRAG atıfları
14/40 soruda buluyor). Tam değerlendirme (40 soru × ~17 sn) yarım saat sürer; bu araç yalnızca varlık bağlama için
küçük bir model çağrısı yapar ve birkaç dakikada bitip dört pasaj seçme stratejisini yan yana koyar:

  anahtar_graf    mevcut yöntem: graf aday sayfaları, anahtar sözcük örtüşmesiyle 6 parça
  gomme_graf      graf aday sayfaları, gömme (embedding) benzerliğiyle 6 parça
  gomme_birlesik  graf aday sayfaları + vektör aramasının sayfaları, gömme benzerliğiyle 6 parça
  vektor_k4       vektör RAG baseline'ı: tüm korpustan en yakın 4 parça

Ölçütler (soru başına):
  sayfa_herhangi  altın kaynak sayfalardan en az biri pasajlarda var
  sayfa_hepsi     tüm altın kaynak sayfalar pasajlarda var (çok adımlı sorular için asıl ölçüt)
  kanit_orani     altın kanıt cümlelerinin sözcüklerinin pasajlarda bulunan payı (parça sınırı kesse de çalışır)

Kullanım (Neo4j + Ollama açıkken): python -m src.olcum.erisim [--yaz results/erisim.json]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Callable

STRATEJILER = ("anahtar_graf", "gomme_graf", "gomme_birlesik", "vektor_k4")
N_PASAJ = 6


def _sozcukler(metin: str) -> set[str]:
    return set(re.findall(r"\w+", (metin or "").lower()))


def kanitlari_yukle(yol: str | Path = "data/test_seti/sorular.csv") -> dict[str, dict]:
    """{soru_id: {"tur", "kaynaklar": [...], "kanitlar": [...]}} (kanit_* sütunları altın kanıt cümleleridir)."""
    cikti = {}
    with open(yol, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if not r.get("soru") or not r.get("cevap"):
                continue
            cikti[r["no"]] = {"tur": r["tur"],
                              "kaynaklar": [r[f"kaynak_{i}"] for i in (1, 2, 3) if r.get(f"kaynak_{i}")],
                              "kanitlar": [r[f"kanit_{i}"] for i in (1, 2, 3) if r.get(f"kanit_{i}")]}
    return cikti


def olc(pasajlar: list[tuple[str, str]], kaynaklar: list[str], kanitlar: list[str]) -> dict:
    """Tek soru, tek strateji için üç ölçüt."""
    sayfalar = {sid for sid, _ in pasajlar}
    havuz = set().union(*[_sozcukler(t) for _, t in pasajlar]) if pasajlar else set()
    oranlar = []
    for k in kanitlar:
        s = _sozcukler(k)
        if s:
            oranlar.append(len(s & havuz) / len(s))
    return {"sayfa_herhangi": bool(set(kaynaklar) & sayfalar),
            "sayfa_hepsi": bool(kaynaklar) and set(kaynaklar) <= sayfalar,
            "kanit_orani": statistics.mean(oranlar) if oranlar else 0.0}


def stratejileri_uygula(soru: str, graf_sayfalari: list[str], indeks, sayfa_metni: Callable[[str], str | None],
                        n: int = N_PASAJ) -> dict[str, list[tuple[str, str]]]:
    from src.graphrag.pipeline import pasaj_sec, pasaj_sec_gomme

    vektor_sayfalari = list(dict.fromkeys(p.source_id for p in indeks.ara(soru, n)))
    birlesik = graf_sayfalari + [s for s in vektor_sayfalari if s not in graf_sayfalari]
    return {
        "anahtar_graf": pasaj_sec(soru, graf_sayfalari, sayfa_metni, n=n) if graf_sayfalari else [],
        "gomme_graf": pasaj_sec_gomme(soru, graf_sayfalari, indeks.ara, n=n),
        "gomme_birlesik": pasaj_sec_gomme(soru, birlesik, indeks.ara, n=n),
        "vektor_k4": [(p.source_id, p.text) for p in indeks.ara(soru, 4)],
    }


def calistir(sorular: list[dict], kanit: dict[str, dict], graf_sayfalari_fn: Callable[[str], list[str]],
             indeks, sayfa_metni: Callable[[str], str | None]) -> list[dict]:
    satirlar = []
    for q in sorular:
        k = kanit[q["id"]]
        try:
            graf = graf_sayfalari_fn(q["soru"])
        except Exception:  # graf/model hatası tek soruyu bozar, ölçümü durdurmaz: graf stratejileri boş sayılır
            graf = []
        for ad, pasajlar in stratejileri_uygula(q["soru"], graf, indeks, sayfa_metni).items():
            satirlar.append({"id": q["id"], "tur": k["tur"], "strateji": ad, "graf_aday_sayisi": len(graf),
                             **olc(pasajlar, k["kaynaklar"], k["kanitlar"])})
    return satirlar


def ozet(satirlar: list[dict]) -> dict:
    out = {}
    for ad in STRATEJILER:
        s = [x for x in satirlar if x["strateji"] == ad]
        if not s:
            continue
        tur = defaultdict(list)
        for x in s:
            tur[x["tur"]].append(x)
        out[ad] = {"n": len(s),
                   "sayfa_herhangi": sum(x["sayfa_herhangi"] for x in s),
                   "sayfa_hepsi": sum(x["sayfa_hepsi"] for x in s),
                   "kanit_orani": statistics.mean(x["kanit_orani"] for x in s),
                   "turler": {t: {"n": len(g), "sayfa_hepsi": sum(x["sayfa_hepsi"] for x in g),
                                  "kanit_orani": statistics.mean(x["kanit_orani"] for x in g)}
                              for t, g in tur.items()}}
    return out


def rapor(o: dict) -> str:
    satir = ["| Strateji | Soru | Sayfa (herhangi) | Sayfa (hepsi) | Kanıt oranı |", "|---|---|---|---|---|"]
    for ad, v in o.items():
        satir.append(f"| {ad} | {v['n']} | {v['sayfa_herhangi']} | {v['sayfa_hepsi']} | "
                     f"{v['kanit_orani']:.3f} |".replace(".", ","))
    return "\n".join(satir) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cevap üretmeden erişim kalitesini ölçer")
    ap.add_argument("--yaz", help="ayrıntılı sonucu JSON olarak bu dosyaya yaz")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    import os

    from src.graf.extractor import ollama_generate
    from src.graf.writer import neo4j_reader, neo4j_runner
    from src.graphrag.degerlendir import sayfa_okuyucu
    from src.graphrag.pipeline import VARSAYILAN_DERINLIK, kanit_topla, sayfa_adaylari
    from src.rag import vektor

    model, url = os.getenv("OLLAMA_MODEL", "llama3.1:8b"), os.getenv("OLLAMA_URL", "http://localhost:11434")
    gen = lambda p: ollama_generate(p, model, url)
    _, driver = neo4j_runner(os.getenv("NEO4J_URI", "bolt://localhost:7687"), os.getenv("NEO4J_USER", "neo4j"),
                             os.getenv("NEO4J_PASSWORD", "paragoz-dev-sifre"))
    okuyucu = neo4j_reader(driver)
    indeks = vektor.Indeks.kur(vektor.sayfalari_yukle("data/ham"))

    def graf_sayfalari(soru: str) -> list[str]:
        _, _, ids = kanit_topla(okuyucu, soru, gen)
        return sayfa_adaylari(okuyucu, ids, derinlik=VARSAYILAN_DERINLIK) if ids else []

    sorular = vektor.sorulari_yukle()[: a.limit]
    satirlar = calistir(sorular, kanitlari_yukle(), graf_sayfalari, indeks, sayfa_okuyucu())
    driver.close()
    o = ozet(satirlar)
    print(rapor(o))
    if a.yaz:
        Path(a.yaz).parent.mkdir(exist_ok=True)
        Path(a.yaz).write_text(json.dumps({"ozet": o, "satirlar": satirlar}, ensure_ascii=False, indent=1),
                               encoding="utf-8")
        print(f"yazıldı: {a.yaz}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
