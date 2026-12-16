"""Hata analizi (Hafta 6): hangi sorular neden kaybediliyor? Model çalıştırmadan, kayıtlı ölçüm dosyalarından üretilir.

Girdi: results/puanlar.csv (soru bazında F1, gecikme, doğru sayfa atıfta mı),
       results/vektor-sonuc.json (vektör RAG'in bulduğu sayfalar), data/test_seti/sorular.csv (doğru kaynak sayfalar).
Kullanım: python -m src.olcum.hata_analizi            (Markdown'ı ekrana yazar)
          python -m src.olcum.hata_analizi --yaz docs/15-hata-analizi-veri.md

GraphRAG sorusu şu gruplardan birine girer (yalnızca sistemin gerçek çıktısından, tahmin yok):
  dogru            F1 = 1
  kismi            0,5 <= F1 < 1   (cevap kısmen doğru ya da fazla/eksik sözcük)
  sayfa_yok        F1 < 0,5 ve doğru kaynak sayfa GraphRAG'in atıflarında yok  -> erişim sorunu
  sayfa_var_yanlis F1 < 0,5 ve doğru sayfa atıflarda var                       -> üretim / ayrıntı sorunu
Uyarı: GraphRAG için "doğru sayfa" atıf düzeyinde, vektör RAG için ilk 3 parça düzeyinde ölçülür; iki sayı birebir
aynı şeyi söylemez (graf sayfayı bulup atıf yapmamış olabilir). Yine de fark erişimin darboğaz olduğunu gösterir."""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

GRUPLAR = {
    "dogru": "Doğru (F1 = 1)",
    "kismi": "Kısmen doğru (0,5 ≤ F1 < 1)",
    "sayfa_yok": "Yanlış, doğru sayfa atıfta yok (erişim sorunu)",
    "sayfa_var_yanlis": "Yanlış, doğru sayfa atıfta var (üretim sorunu)",
}
UZUN_GECIKME_MS = 60_000


def grup(f1: float, sayfa_atifta: bool) -> str:
    if f1 >= 0.999:
        return "dogru"
    if f1 >= 0.5:
        return "kismi"
    return "sayfa_var_yanlis" if sayfa_atifta else "sayfa_yok"


def oku(puan_yolu="results/puanlar.csv", vektor_yolu="results/vektor-sonuc.json",
        soru_yolu="data/test_seti/sorular.csv") -> list[dict]:
    puan = {r["id"]: r for r in csv.DictReader(Path(puan_yolu).open(encoding="utf-8-sig"), delimiter=";")}
    vektor = {q["id"]: q for q in json.loads(Path(vektor_yolu).read_text(encoding="utf-8"))["questions"]}
    sorular = {r["no"]: r for r in csv.DictReader(Path(soru_yolu).open(encoding="utf-8-sig"), delimiter=";")}
    out = []
    for i, p in puan.items():
        kaynaklar = {sorular[i][k] for k in ("kaynak_1", "kaynak_2", "kaynak_3") if sorular.get(i, {}).get(k)}
        bulunan = set(vektor.get(i, {}).get("vector", {}).get("retrieved", []))
        f1g, f1v = float(p["f1_graphrag"]), float(p["f1_vektor"])
        sayfa = bool(int(p["graphrag_dogru_sayfa_atifta"]))
        out.append({"id": i, "tur": p["tur"], "f1_graf": f1g, "f1_vektor": f1v, "sayfa_graf": sayfa,
                    "sayfa_vektor": bool(kaynaklar & bulunan), "gecikme_ms": float(p["gecikme_graphrag_ms"]),
                    "grup": grup(f1g, sayfa)})
    return out


def ozet(satirlar: list[dict]) -> dict:
    n = len(satirlar)
    gruplar = Counter(s["grup"] for s in satirlar)
    erisim_kacak = [s for s in satirlar if s["grup"] == "sayfa_yok"]
    gecikmeler = sorted(s["gecikme_ms"] for s in satirlar)
    return {
        "n": n,
        "gruplar": {k: gruplar.get(k, 0) for k in GRUPLAR},
        "sayfa_graf": sum(s["sayfa_graf"] for s in satirlar),
        "sayfa_vektor": sum(s["sayfa_vektor"] for s in satirlar),
        "yalniz_vektor_buldu": sum(1 for s in satirlar if s["sayfa_vektor"] and not s["sayfa_graf"]),
        "yalniz_graf_atifta": sum(1 for s in satirlar if s["sayfa_graf"] and not s["sayfa_vektor"]),
        "erisim_kacagi_vektor_buldu": sum(1 for s in erisim_kacak if s["sayfa_vektor"]),
        "graf_kazandi": sum(1 for s in satirlar if s["f1_graf"] > s["f1_vektor"] + 0.05),
        "vektor_kazandi": sum(1 for s in satirlar if s["f1_vektor"] > s["f1_graf"] + 0.05),
        "esit": sum(1 for s in satirlar if abs(s["f1_graf"] - s["f1_vektor"]) <= 0.05),
        "uzun_gecikme": [(s["id"], s["gecikme_ms"]) for s in satirlar if s["gecikme_ms"] > UZUN_GECIKME_MS],
        "ortanca_gecikme_ms": statistics.median(gecikmeler),
        "f1_graf": statistics.mean(s["f1_graf"] for s in satirlar),
        "f1_vektor": statistics.mean(s["f1_vektor"] for s in satirlar),
    }


def _f(x: float) -> str:
    return f"{x:.3f}".replace(".", ",")


def rapor(satirlar: list[dict]) -> str:
    o = ozet(satirlar)
    n = o["n"]
    cikti = ["### Hata grupları (GraphRAG, %d soru)\n" % n, "| Grup | Soru | Pay |", "|---|---|---|"]
    for k, ad in GRUPLAR.items():
        cikti.append(f"| {ad} | {o['gruplar'][k]} | %{100 * o['gruplar'][k] / n:.0f} |".replace(".", ","))
    cikti += ["", "### Türe göre", "", "| Tür | Soru | Doğru | Kısmen | Erişim sorunu | Üretim sorunu | GraphRAG F1 | Vektör F1 |",
              "|---|---|---|---|---|---|---|---|"]
    tur = defaultdict(list)
    for s in satirlar:
        tur[s["tur"]].append(s)
    for t in ("tek", "iki", "uc", "celiski"):
        g = tur.get(t, [])
        if not g:
            continue
        c = Counter(s["grup"] for s in g)
        cikti.append(f"| {t} | {len(g)} | {c['dogru']} | {c['kismi']} | {c['sayfa_yok']} | {c['sayfa_var_yanlis']} | "
                     f"{_f(statistics.mean(s['f1_graf'] for s in g))} | {_f(statistics.mean(s['f1_vektor'] for s in g))} |")
    cikti += ["", "### Doğru kaynak sayfaya ulaşma", "", "| Ölçüt | Soru |", "|---|---|",
              f"| Vektör RAG'in ilk 3 parçası doğru sayfayı içeriyor | {o['sayfa_vektor']}/{n} |",
              f"| GraphRAG'in atıflarında doğru sayfa var | {o['sayfa_graf']}/{n} |",
              f"| Yalnızca vektör RAG doğru sayfaya ulaşmış | {o['yalniz_vektor_buldu']} |",
              f"| Yalnızca GraphRAG doğru sayfayı atfetmiş | {o['yalniz_graf_atifta']} |",
              f"| GraphRAG'in erişim kaçaklarından vektörün bulduğu | {o['erisim_kacagi_vektor_buldu']}/{o['gruplar']['sayfa_yok']} |",
              "", "### Soru bazında karşılaştırma", "", "| Sonuç | Soru |", "|---|---|",
              f"| GraphRAG daha iyi (F1 farkı > 0,05) | {o['graf_kazandi']} |",
              f"| Vektör RAG daha iyi | {o['vektor_kazandi']} |", f"| Eşit | {o['esit']} |",
              "", "### Gecikme", "",
              "Ortanca " + f"{o['ortanca_gecikme_ms'] / 1000:.1f}".replace(".", ",") + " sn."]
    if o["uzun_gecikme"]:
        cikti.append("60 sn'yi aşan sorular: " + ", ".join(f"{i} ({ms / 1000:.0f} sn)" for i, ms in o["uzun_gecikme"])
                     + ". Bu tür sınırsız beklemeler artık `OLLAMA_TIMEOUT_SN` (varsayılan 120 sn) ile kesilir.")
    return "\n".join(cikti) + "\n"


def tur_ozeti(satirlar: list[dict]) -> list[dict]:
    """Soru türü başına grup sayıları ve ortalama F1 (arayüz grafikleri için)."""
    tur = defaultdict(list)
    for s in satirlar:
        tur[s["tur"]].append(s)
    out = []
    for t in ("tek", "iki", "uc", "celiski"):
        g = tur.get(t, [])
        if g:
            c = Counter(s["grup"] for s in g)
            out.append({"tur": t, "soru": len(g), "gruplar": {k: c.get(k, 0) for k in GRUPLAR},
                        "f1_graf": statistics.mean(s["f1_graf"] for s in g),
                        "f1_vektor": statistics.mean(s["f1_vektor"] for s in g)})
    return out


def json_ozeti(satirlar: list[dict]) -> dict:
    """Gateway yalnızca ./results klasörünü görür; arayüzün ihtiyacı olan her şey tek dosyada toplanır."""
    o = ozet(satirlar)
    o["uzun_gecikme"] = [{"id": i, "ms": ms} for i, ms in o["uzun_gecikme"]]
    o["gruplar_adlari"] = GRUPLAR
    o["turler"] = tur_ozeti(satirlar)
    o["sorular"] = [{"id": s["id"], "tur": s["tur"], "f1_graf": s["f1_graf"], "f1_vektor": s["f1_vektor"],
                     "grup": s["grup"]} for s in satirlar]
    return o


JSON_YOLU = Path("results/hata-analizi.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yaz", help="Markdown çıktıyı bu dosyaya yaz")
    ap.add_argument("--json", action="store_true", help=f"arayüz için {JSON_YOLU} dosyasını da yaz")
    a = ap.parse_args(argv)
    satirlar = oku()
    if a.json:
        JSON_YOLU.write_text(json.dumps(json_ozeti(satirlar), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"yazıldı: {JSON_YOLU}")
    metin = rapor(satirlar)
    if a.yaz:
        Path(a.yaz).write_text(metin, encoding="utf-8")
        print(f"yazıldı: {a.yaz}")
    else:
        print(metin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
