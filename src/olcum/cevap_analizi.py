"""Cevap analizi: doğru kanıt pasajlarda VARKEN cevap neden yanlış?

src.olcum.erisim, GraphRAG'in modele giden pasajlarında altın kanıtın çoğunlukla bulunduğunu gösterdi. Bu araç
cevap tarafına bakar. Her soru için F1'in yanında kesinlik (precision: cevabın kaç kelimesi doğru) ve duyarlılık
(recall: altın cevabın kaç kelimesi cevapta var) ayrı verilir:
  - recall yüksek, precision düşük  -> cevap doğru ama fazla uzun (biçim sorunu, F1'i düşürür)
  - recall düşük                    -> model yanlış ya da eksik bilgi verdi (üretim sorunu)
  - "Kanıt yok"                     -> model pasajlarda cevabı bulamayıp vazgeçti

Kullanım (results/graphrag.json, vektor-sonuc.json ve erisim.json varken):
  python -m src.olcum.cevap_analizi [--erisim results/erisim.json] [--yaz results/cevap-analizi.md]
Çıktıda yalnızca kısa altın cevaplar ve model cevapları yer alır, sayfa metni yoktur."""
from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from .metrics import _tokens, token_f1

KANIT_YOK_ESIGI = "kanıt yok"
KANIT_VAR_ESIK = 0.9   # pasajlarda altın kanıt sözcüklerinin bu payı varsa "kanıt pasajda var" sayılır


def pr(pred: str, gold: str) -> tuple[float, float]:
    """(precision, recall) kelime düzeyinde, token_f1 ile aynı normalleştirme."""
    p, g = _tokens(pred), _tokens(gold)
    if not p or not g:
        return 0.0, 0.0
    ortak = sum((Counter(p) & Counter(g)).values())
    return ortak / len(p), ortak / len(g)


def sinifla(f1: float, recall: float, precision: float, kanit_yok: bool) -> str:
    if f1 >= 0.999:
        return "dogru"
    if kanit_yok:
        return "kanit_yok_dedi"
    if recall >= 0.8 and precision < 0.6:
        return "dogru_ama_uzun"
    if recall >= 0.5:
        return "kismi"
    return "yanlis"


def satirlar_olustur(graf: dict, vektor: dict, erisim: dict | None = None) -> list[dict]:
    v = {q["id"]: q for q in vektor["questions"]}
    e = {}
    for x in (erisim or {}).get("satirlar", []):
        if x["strateji"] == "anahtar_graf":
            e[x["id"]] = x
    out = []
    for q in graf["questions"]:
        gold, ga = q["gold"], q["graph"].get("answer", "") or ""
        va = v.get(q["id"], {}).get("vector", {}).get("answer", "") or ""
        gp, gr = pr(ga, gold)
        vp, vr = pr(va, gold)
        f1g, f1v = token_f1(ga, gold), token_f1(va, gold)
        ky = KANIT_YOK_ESIGI in ga.lower()
        out.append({"id": q["id"], "tur": q.get("tur", ""), "gold": gold, "graf": ga, "vektor": va,
                    "f1_graf": f1g, "f1_vektor": f1v, "p_graf": gp, "r_graf": gr, "p_vektor": vp, "r_vektor": vr,
                    "kelime_gold": len(_tokens(gold)), "kelime_graf": len(_tokens(ga)),
                    "kelime_vektor": len(_tokens(va)), "kanit_yok": ky,
                    "kanit_orani": e.get(q["id"], {}).get("kanit_orani"),
                    "ms_graf": q["graph"].get("latency_ms"),
                    "ms_vektor": v.get(q["id"], {}).get("vector", {}).get("latency_ms"),
                    "sinif": sinifla(f1g, gr, gp, ky)})
    return out


def _yuzdelik(degerler: list[float], p: float) -> float:
    """En yakın sıra (nearest-rank) yüzdeliği; olcum.run ile aynı tanım."""
    if not degerler:
        return 0.0
    d = sorted(degerler)
    return d[max(0, math.ceil(p * len(d)) - 1)]


def ozet(s: list[dict]) -> dict:
    n = len(s)
    ms = [x["ms_graf"] for x in s if x.get("ms_graf") is not None]
    msv = [x["ms_vektor"] for x in s if x.get("ms_vektor") is not None]
    ort = lambda anahtar, g=s: statistics.mean(x[anahtar] for x in g) if g else 0.0
    kanitli = [x for x in s if x["kanit_orani"] is not None and x["kanit_orani"] >= KANIT_VAR_ESIK]
    return {"n": n, "siniflar": dict(Counter(x["sinif"] for x in s)),
            "f1_graf": ort("f1_graf"), "f1_vektor": ort("f1_vektor"),
            "p_graf": ort("p_graf"), "r_graf": ort("r_graf"), "p_vektor": ort("p_vektor"), "r_vektor": ort("r_vektor"),
            "kelime_gold": ort("kelime_gold"), "kelime_graf": ort("kelime_graf"), "kelime_vektor": ort("kelime_vektor"),
            "ms_graf_ortanca": statistics.median(ms) if ms else 0.0, "ms_graf_p95": _yuzdelik(ms, 0.95),
            "ms_vektor_ortanca": statistics.median(msv) if msv else 0.0, "ms_vektor_p95": _yuzdelik(msv, 0.95),
            "en_yavas": [(x["id"], x["ms_graf"]) for x in sorted((x for x in s if x.get("ms_graf") is not None),
                                                                  key=lambda x: -x["ms_graf"])[:5]],
            "kanit_yok": sum(x["kanit_yok"] for x in s),
            "kanit_pasajda_var": len(kanitli),
            "kanit_pasajda_var_ama_f1_dusuk": sum(1 for x in kanitli if x["f1_graf"] < 0.5)}


def _f(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def rapor(s: list[dict], en_fazla: int = 12) -> str:
    o = ozet(s)
    L = [f"### Cevap analizi ({o['n']} soru)", "",
         "| Ölçüt | GraphRAG | Vektör RAG |", "|---|---|---|",
         f"| Ortalama F1 | {_f(o['f1_graf'])} | {_f(o['f1_vektor'])} |",
         f"| Ortalama kesinlik (cevabın doğru kelime payı) | {_f(o['p_graf'])} | {_f(o['p_vektor'])} |",
         f"| Ortalama duyarlılık (altın cevabın cevapta bulunan payı) | {_f(o['r_graf'])} | {_f(o['r_vektor'])} |",
         f"| Ortalama kelime sayısı (altın cevap {o['kelime_gold']:.1f}) | {o['kelime_graf']:.1f} | {o['kelime_vektor']:.1f} |".replace(".", ","),
         f"| Gecikme ortanca / p95 (sn) | {o['ms_graf_ortanca'] / 1000:.1f} / {o['ms_graf_p95'] / 1000:.1f} | "
         f"{o['ms_vektor_ortanca'] / 1000:.1f} / {o['ms_vektor_p95'] / 1000:.1f} |".replace(".", ","),
         "", "En yavaş 5 GraphRAG sorusu: " + ", ".join(f"{i} ({ms / 1000:.0f} sn)" for i, ms in o["en_yavas"]),
         "", "### GraphRAG cevap sınıfları", "", "| Sınıf | Soru |", "|---|---|"]
    for k in ("dogru", "dogru_ama_uzun", "kismi", "yanlis", "kanit_yok_dedi"):
        L.append(f"| {k} | {o['siniflar'].get(k, 0)} |")
    L += ["", f"Kanıtın pasajlarda bulunduğu (≥%{int(KANIT_VAR_ESIK * 100)}) soru: {o['kanit_pasajda_var']}; "
              f"bunların {o['kanit_pasajda_var_ama_f1_dusuk']}'inde GraphRAG F1 < 0,5.", ""]
    kotu = sorted((x for x in s if x["sinif"] != "dogru"), key=lambda x: x["f1_graf"])[:en_fazla]
    L += ["### En düşük F1'li örnekler", "", "| Soru | Altın cevap | GraphRAG | Vektör RAG | F1 (graf/vektör) | Sınıf |",
          "|---|---|---|---|---|---|"]
    kes = lambda t: (t[:90] + "…") if len(t) > 90 else t
    for x in kotu:
        L.append(f"| {x['id']} | {kes(x['gold'])} | {kes(x['graf'])} | {kes(x['vektor'])} | "
                 f"{_f(x['f1_graf'])}/{_f(x['f1_vektor'])} | {x['sinif']} |".replace("\n", " "))
    return "\n".join(L) + "\n"


CSV_SUTUNLAR = ("id", "tur", "gold", "graf", "vektor", "f1_graf", "f1_vektor", "kelime_gold", "kelime_graf",
                "kelime_vektor", "kanit_orani", "ms_graf", "ms_vektor", "sinif")


def csv_yaz(satirlar: list[dict], yol: str) -> None:
    """Tüm soruların kısa cevapları tek dosyada (sayfa metni yok, repoya konabilir)."""
    import csv
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(CSV_SUTUNLAR)
        for x in satirlar:
            w.writerow([round(x[k], 3) if isinstance(x[k], float) else (x[k] if x[k] is not None else "")
                        for k in CSV_SUTUNLAR])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cevap tarafı hata analizi")
    ap.add_argument("--graf", default="results/graphrag.json")
    ap.add_argument("--vektor", default="results/vektor-sonuc.json")
    ap.add_argument("--erisim", default="results/erisim.json")
    ap.add_argument("--yaz")
    ap.add_argument("--csv", help="40 sorunun tüm cevaplarını CSV olarak yaz (ör. results/cevap-analizi.csv)")
    a = ap.parse_args(argv)
    oku = lambda y: json.loads(Path(y).read_text(encoding="utf-8"))
    erisim = oku(a.erisim) if Path(a.erisim).exists() else None
    satirlar = satirlar_olustur(oku(a.graf), oku(a.vektor), erisim)
    metin = rapor(satirlar)
    if a.csv:
        csv_yaz(satirlar, a.csv)
        print(f"yazıldı: {a.csv}")
    if a.yaz:
        Path(a.yaz).write_text(metin, encoding="utf-8")
        print(f"yazıldı: {a.yaz}")
    print(metin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
