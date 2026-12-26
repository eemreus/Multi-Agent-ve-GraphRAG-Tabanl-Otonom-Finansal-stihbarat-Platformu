"""40 test sorusunu GraphRAG ile cevaplar ve src.olcum.run biçiminde sonuç yazar.
Kullanım: python -m src.graphrag.degerlendir [--limit 5]  ->  results/graphrag.json"""
from __future__ import annotations

import argparse
import csv
import json
import os
import time
from pathlib import Path

from src.graf.extractor import ollama_generate, ollama_generate_duz
from src.graf.writer import neo4j_reader, neo4j_runner

from .pipeline import cevapla


def sorular() -> list[dict]:
    return list(csv.DictReader(Path("data/test_seti/sorular.csv").open(encoding="utf-8-sig"), delimiter=";"))


def kaynak_metinleri() -> dict[str, str]:
    """Atıf denetiminde kullanılan kaynak havuzu: data/ham altındaki TÜM sayfalar. Eskiden yalnızca test setinin 40
    sayfası vardı; hibrit erişim havuzdaki başka bir sayfaya atıf yapınca "kaynak yok" diye uydurma sayılıyor ve
    oran %21,9 çıkıyordu (ölçüm hatası, gerçek uydurma değil)."""
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(Path("data/ham").rglob("*.txt"))
            if not p.name.startswith("_")}


def sayfa_okuyucu():
    onbellek: dict = {}

    def oku(sid: str):
        if sid not in onbellek:
            f = next(Path("data/ham").glob(f"*/{sid}.txt"), None)
            onbellek[sid] = f.read_text(encoding="utf-8") if f else None
        return onbellek[sid]
    return oku


def calistir(query, generate, qs: list[dict], sayfa_metni=None, ek_sayfalar=None, pasaj_fn=None, mod="json",
             uret_cevap=None) -> dict:
    """Her soru ayrı denenir: tek soruda model/graf hatası olursa ölçüm durmaz, o soru "hata" alanıyla kaydedilir
    (cevabı boş sayılır, F1 0 olur) ve sonuç dosyasında görünür. Bağlantı hatasının sessizce "Kanıt yok" sayılıp
    ölçümü bozması engellenir."""
    sonuc = []
    for r in qs:
        t0 = time.perf_counter()
        try:
            s = cevapla(query, r["soru"], generate, sayfa_metni, ek_sayfalar=ek_sayfalar, pasaj_fn=pasaj_fn, mod=mod, uret_cevap=uret_cevap)
            graph = {"answer": s.cevap, "latency_ms": s.gecikme_ms, "citations": s.atiflar,
                     "kanit_sayisi": s.kanit_sayisi, "atilan_atif": s.atilan_atif}
        except Exception as e:
            from src.hatalar import siniflandir
            graph = {"answer": "", "latency_ms": (time.perf_counter() - t0) * 1000, "citations": [],
                     "kanit_sayisi": 0, "atilan_atif": 0, "hata": siniflandir(e)}
        sonuc.append({"id": r["no"], "tur": r["tur"], "gold": r["cevap"], "graph": graph})
    return {"questions": sonuc}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--hibrit", action="store_true",
                    help="graf sayfalarına vektör aramasının sayfalarını ekle (sonuç results/graphrag-hibrit.json)")
    ap.add_argument("--gomme", action="store_true",
                    help="aday sayfa parçalarını gömme benzerliğiyle sırala (sonuç results/graphrag-gomme.json)")
    ap.add_argument("--mod", choices=("json", "sade", "sade_iliski"), default="json",
                    help="sade: düz cevap, atıf kaynaktan türetilir (results/graphrag-sade.json); "
                         "sade_iliski: aynısı + graf ilişkileri istemde")
    a = ap.parse_args(argv)
    model = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
    url = os.getenv("OLLAMA_URL", "http://localhost:11434")
    gen = lambda p: ollama_generate(p, model, url)
    gen_duz = lambda p: ollama_generate_duz(p, model, url)[0]  # sade mod cevabı JSON'a zorlanmaz
    _, driver = neo4j_runner(os.getenv("NEO4J_URI", "bolt://localhost:7687"), os.getenv("NEO4J_USER", "neo4j"),
                             os.getenv("NEO4J_PASSWORD", "paragoz-dev-sifre"))
    ek_sayfalar = pasaj_fn = None
    if a.hibrit or a.gomme:
        from src.graphrag.pipeline import pasaj_sec_gomme
        from src.rag import vektor
        indeks = vektor.Indeks.kur(vektor.sayfalari_yukle("data/ham"))
        if a.hibrit:
            ek_sayfalar = lambda soru: list(dict.fromkeys(p.source_id for p in indeks.ara(soru, 6)))
        if a.gomme:
            pasaj_fn = lambda soru, adaylar: pasaj_sec_gomme(soru, adaylar, indeks.ara)
    out = calistir(neo4j_reader(driver), gen, sorular()[: a.limit], sayfa_okuyucu(), ek_sayfalar, pasaj_fn, a.mod, gen_duz)
    out["sources"] = kaynak_metinleri()
    Path("results").mkdir(exist_ok=True)
    yol = "results/graphrag" + ("-hibrit" if a.hibrit else "") + ("-gomme" if a.gomme else "") \
        + ("" if a.mod == "json" else "-" + a.mod.replace("_", "-")) + ".json"
    Path(yol).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    hatali = sum(1 for q in out["questions"] if q["graph"].get("hata"))
    print(f"{len(out['questions'])} soru yazıldı: {yol}" + (f" ({hatali} soruda hata, sonuçta 'hata' alanı var)" if hatali else ""))
    driver.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
