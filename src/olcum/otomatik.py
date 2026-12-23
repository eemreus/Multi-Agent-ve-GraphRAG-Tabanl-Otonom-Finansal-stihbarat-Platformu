"""Otomatik deney: ayarları dener, en iyisini seçer, 40 soruda ölçer ve sonuç dosyalarını yazar.

  python -m src.olcum.otomatik                 # tam deney (süre bütçesi 90 dk)
  python -m src.olcum.otomatik --sadece-erisim # yalnızca arama aşaması (model cevap üretmez, birkaç dakika)

Gerekenler: data/ham altında sayfa metinleri, çalışan Ollama (bge-m3 + en az bir sohbet modeli). Neo4j açıksa graf
oradan, değilse data/cikarim önbelleğinden okunur.

Yöntem
  1) Arama aşaması: parça boyu, parça sayısı ve arama yolları denenir. Ölçüt: soruların kanıt cümleleri modele
     verilecek metne giriyor mu. Model cevap üretmediği için hızlıdır.
  2) Cevap aşaması: en iyi arama ayarları ve kurulu modeller gerçek cevap üretimiyle denenir (F1 ve süre).
  Seçim yalnızca soruların YARISINDA (geliştirme kümesi) yapılır; diğer yarı ayarlamaya hiç katılmaz ve ayrıca
  raporlanır. Böylece ayarın test sorularına uydurulup uydurulmadığı görülür.
  Karşılaştırma tabanı: vektör RAG iki istemle ölçülür (eski istem ve GraphRAG ile aynı kısa cevap biçimi) ve
  güçlü olanı esas alınır. Biçim farkından gelen puan GraphRAG'e yazılmaz.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import time
from collections import defaultdict
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path

from src.graphrag import ollama
from src.graphrag.motor import AYAR_YOLU, Ayar, Motor
from src.ortam import env_yukle
from src.rag import vektor

from . import deneyler, hata_analizi
from .metrics import TARGETS, Citation, f1_gain, fabricated_citation_rate, mean_f1, percentile, token_f1

F1_HEDEF = 0.70
MODEL_ADAYLARI = ("llama3.1:8b", "qwen2.5:7b", "gemma3:4b", "qwen2.5:3b")
KISA_VEKTOR_ISTEMI = """Aşağıdaki kaynak parçalarına dayanarak soruyu Türkçe cevapla.
Cevap yalnızca sorulan bilgi olsun: ad, sayı, tarih ya da kısa ifade. Soruyu tekrar etme, açıklama ekleme.
Birden fazla şey soruluyorsa hepsini "; " ile ayır. Cevap parçalarda yoksa "Kanıt yok" yaz.

Parçalar:
{baglam}

Soru: {soru}
Cevap:"""


def _bosluk(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def sorulari_oku(yol: str | Path = "data/test_seti/sorular.csv") -> list[dict]:
    with open(yol, encoding="utf-8-sig", newline="") as f:
        return [{"id": r["no"], "tur": r["tur"], "soru": r["soru"], "gold": r["cevap"],
                 "kanitlar": [(r[f"kanit_{n}"], r[f"kaynak_{n}"]) for n in "123" if r.get(f"kanit_{n}")]}
                for r in csv.DictReader(f, delimiter=";") if r.get("soru") and r.get("cevap")]


def bol(sorular: list[dict]) -> tuple[list[dict], list[dict]]:
    """(geliştirme, ayrılmış) — her soru türünden sırayla bir o yana bir bu yana."""
    sayac: dict[str, int] = defaultdict(int)
    gelistirme, ayrilmis = [], []
    for s in sorular:
        (gelistirme if sayac[s["tur"]] % 2 == 0 else ayrilmis).append(s)
        sayac[s["tur"]] += 1
    return gelistirme, ayrilmis


# ---------- 1. aşama: arama ----------

def erisim_puani(motor: Motor, sorular: list[dict]) -> dict:
    kanit, tam, sayfa = [], [], []
    for s in sorular:
        parcalar, _ = motor.ara(s["soru"])
        metin = _bosluk(" ".join(p.metin for p in parcalar))
        var = [_bosluk(k) in metin for k, _ in s["kanitlar"]]
        gold = {kaynak for _, kaynak in s["kanitlar"]}
        kanit.append(sum(var) / len(var) if var else 0.0)
        tam.append(float(bool(var) and all(var)))
        sayfa.append(len(gold & {p.sid for p in parcalar}) / len(gold) if gold else 0.0)
    n = len(sorular) or 1
    return {"kanit": sum(kanit) / n, "tam": sum(tam) / n, "sayfa": sum(sayfa) / n}


def izgara(temel: Ayar) -> list[Ayar]:
    yollar = ({}, {"graf": False}, {"yogun": False}, {"ikinci_sicrama": False})
    return [replace(temel, parca_boyu=boy, k=k, sayfa_basi=sb, butce=min(6500, int(k * boy * 1.1)), **y)
            for boy, k, sb, y in product((500, 700, 1000), (4, 6, 8), (2, 3), yollar)]


def erisim_taramasi(motor_kur, temel: Ayar, sorular: list[dict], yaz=print) -> list[tuple[dict, Ayar]]:
    motorlar: dict[int, Motor] = {}
    sonuc = []
    for a in izgara(temel):
        if a.parca_boyu not in motorlar:
            yaz(f"  indeks hazırlanıyor (parça boyu {a.parca_boyu})...")
            motorlar[a.parca_boyu] = motor_kur(a)
        m = motorlar[a.parca_boyu]
        m.ayar = a
        sonuc.append((erisim_puani(m, sorular), a))
    # önce bütün kanıtları getiren, sonra kanıt oranı; eşitlikte kısa bağlam (hız)
    sonuc.sort(key=lambda x: (-x[0]["tam"], -x[0]["kanit"], -x[0]["sayfa"], x[1].butce, x[1].k))
    return sonuc


# ---------- 2. aşama: cevap ----------

def cevap_olc(motor: Motor, sorular: list[dict], derinlik: int = 2, yaz=None) -> list[dict]:
    kayitlar = []
    for s in sorular:
        motor._soru_vektoru.clear()  # soru vektörü önbelleği süreyi olduğundan kısa göstermesin
        t0 = time.perf_counter()
        try:
            r = motor.cevapla(s["soru"], derinlik)
            k = {"answer": r.cevap, "latency_ms": r.gecikme_ms, "kanit_sayisi": r.kanit_sayisi,
                 "atilan_atif": r.atilan_atif,
                 "citations": [{"source_id": a["source_id"], "quote": a["quote"]} for a in r.atiflar]}
        except Exception as e:  # tek soruda hata ölçümü durdurmaz; cevap boş sayılır ve görünür kalır
            k = {"answer": "", "latency_ms": (time.perf_counter() - t0) * 1000, "kanit_sayisi": 0,
                 "atilan_atif": 0, "citations": [], "hata": type(e).__name__}
        kayitlar.append({"id": s["id"], "tur": s["tur"], "gold": s["gold"], "graph": k})
        if yaz:
            yaz(f"  {s['id']}  F1={token_f1(k['answer'], s['gold']):.2f}  {k['latency_ms'] / 1000:.1f} sn")
    return kayitlar


def ozetle(kayitlar: list[dict], kaynaklar: dict[str, str], taraf: str = "graph") -> dict:
    if not kayitlar:
        return {"f1": 0.0, "p50": 0.0, "p95": 0.0, "uydurma": 0.0, "hata": 0, "soru": 0}
    ms = [q[taraf]["latency_ms"] for q in kayitlar]
    atiflar = [Citation(**c) for q in kayitlar for c in q[taraf].get("citations", [])]
    return {"f1": mean_f1([q[taraf]["answer"] for q in kayitlar], [q["gold"] for q in kayitlar]),
            "p50": percentile(ms, 50), "p95": percentile(ms),
            "uydurma": fabricated_citation_rate(atiflar, kaynaklar),
            "hata": sum(1 for q in kayitlar if q[taraf].get("hata")), "soru": len(kayitlar)}


def en_iyi(denemeler: list[dict]) -> dict:
    """En yüksek F1; ondan en fazla 0,02 geride olanlar arasında en hızlı (p95)."""
    tavan = max(d["ozet"]["f1"] for d in denemeler)
    return min((d for d in denemeler if d["ozet"]["f1"] >= tavan - 0.02), key=lambda d: d["ozet"]["p95"])


def hedefte(o: dict, taban_f1: float) -> bool:
    return (o["f1"] >= F1_HEDEF and taban_f1 > 0 and f1_gain(o["f1"], taban_f1) >= TARGETS["f1_gain"]
            and o["p95"] <= TARGETS["p95_latency_ms"])


def vektor_olc(indeks: "vektor.Indeks", sorular: list[dict], uret, istem: str) -> list[dict]:
    kayitlar = []
    eski = vektor.PROMPT
    vektor.PROMPT = istem
    try:
        for s in sorular:
            v = vektor.cevapla(s["soru"], indeks, uret)
            kayitlar.append({"id": s["id"], "tur": s["tur"], "gold": s["gold"], "vector": v})
    finally:
        vektor.PROMPT = eski
    return kayitlar


# ---------- yazma ----------

def _yaz_json(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")


def sonuclari_yaz(klasor: Path, sorular: list[dict], graf: list[dict], vek: list[dict],
                  kaynaklar: dict[str, str], soru_yolu: str | Path = "data/test_seti/sorular.csv") -> None:
    _yaz_json(klasor / "graphrag.json", {"sources": kaynaklar, "questions": graf})
    altin = {s["id"]: {k for _, k in s["kanitlar"]} for s in sorular}
    _yaz_json(klasor / "vektor-sonuc.json", {"sources": {}, "questions": vek})
    v = {q["id"]: q for q in vek}
    with (klasor / "puanlar.csv").open("w", encoding="utf-8-sig", newline="") as f:
        y = csv.writer(f, delimiter=";")
        y.writerow(["id", "tur", "f1_graphrag", "f1_vektor", "gecikme_graphrag_ms", "gecikme_vektor_ms",
                    "graphrag_dogru_sayfa_atifta"])
        for q in graf:
            w = v[q["id"]]
            y.writerow([q["id"], q["tur"], round(token_f1(q["graph"]["answer"], q["gold"]), 3),
                        round(token_f1(w["vector"]["answer"], w["gold"]), 3), round(q["graph"]["latency_ms"]),
                        round(w["vector"]["latency_ms"]),
                        int(bool(altin[q["id"]] & {c["source_id"] for c in q["graph"]["citations"]}))])
    satirlar = hata_analizi.oku(klasor / "puanlar.csv", klasor / "vektor-sonuc.json", soru_yolu)
    _yaz_json(klasor / "hata-analizi.json", hata_analizi.json_ozeti(satirlar))


def rapor_yaz(yol: Path, ayar: Ayar, tum: dict, gel: dict, ayr: dict, taban: dict, denemeler: list[dict],
              taban_adi: str, notlar: list[str]) -> str:
    f = lambda x: f"{x:.3f}".replace(".", ",")
    sn = lambda ms: f"{ms / 1000:.2f} sn".replace(".", ",")
    kazanc = f1_gain(tum["graf"]["f1"], taban["f1"]) if taban["f1"] > 0 else None  # taban 0 ise oran anlamsız
    d = lambda tamam: "Karşılandı" if tamam else "KARŞILANMADI"
    satirlar = [
        "# Otomatik deney raporu", "",
        f"Seçilen ayar: `{json.dumps(asdict(ayar), ensure_ascii=False)}`", "",
        "| Ölçüt | Sonuç | Hedef | Durum |", "|---|---|---|---|",
        f"| F1 (40 soru) | {f(tum['graf']['f1'])} | ≥ 0,70 | {d(tum['graf']['f1'] >= F1_HEDEF)} |",
        f"| Vektör RAG'e göre fark ({taban_adi}, F1 {f(taban['f1'])}) | "
        f"{'ölçülemedi' if kazanc is None else f'%{kazanc * 100:+.0f}'} | ≥ +%20 | "
        f"{d(kazanc is not None and kazanc >= TARGETS['f1_gain'])} |",
        f"| p95 gecikme | {sn(tum['graf']['p95'])} (ortanca {sn(tum['graf']['p50'])}) | ≤ 2,5 sn | "
        f"{d(tum['graf']['p95'] <= TARGETS['p95_latency_ms'])} |",
        f"| Uydurma atıf | %{tum['graf']['uydurma'] * 100:.1f} | %0 | {d(tum['graf']['uydurma'] == 0)} |", "",
        f"Geliştirme yarısı F1: {f(gel['f1'])}. Ayarlamaya katılmayan yarı F1: {f(ayr['f1'])}.",
        ("İki değer arasındaki fark büyük: ayar, geliştirme sorularına fazla uymuş olabilir."
         if gel["f1"] - ayr["f1"] > 0.08 else "İki değer yakın: ayar yalnızca geliştirme sorularına uymuş görünmüyor."),
        "",
        "## Denemeler (geliştirme yarısı)", "", "| Deneme | F1 | p95 |", "|---|---|---|",
        *[f"| {x['ad']} | {f(x['ozet']['f1'])} | {sn(x['ozet']['p95'])} |" for x in denemeler], ""]
    if notlar:
        satirlar += ["## Notlar", "", *[f"- {n}" for n in notlar], ""]
    metin = "\n".join(satirlar)
    yol.write_text(metin, encoding="utf-8")
    return metin


# ---------- akış ----------

def kurulu_modeller() -> set[str]:
    import requests
    r = requests.get(f"{ollama.url()}/api/tags", timeout=10)
    r.raise_for_status()
    adlar = {m.get("name", "") for m in r.json().get("models", [])}
    return adlar | {a.removesuffix(":latest") for a in adlar}


def main(argv=None) -> int:
    env_yukle()
    ap = argparse.ArgumentParser()
    ap.add_argument("--sure-dk", type=float, default=90, help="yeni deneme başlatmak için süre bütçesi")
    ap.add_argument("--sadece-erisim", action="store_true")
    ap.add_argument("--modeller", help="virgülle ayrılmış model adları (boşsa kurulu adaylar)")
    a = ap.parse_args(argv)
    basla = time.monotonic()

    from src.graphrag.korpus import sayfalari_oku
    from src.graphrag.kurulum import MotorYoneticisi

    sayfalar = sayfalari_oku("data/ham")
    if not sayfalar:
        print("data/ham altında sayfa metni yok. Önce: python -m src.toplama.indir (ya da --zip arsiv.zip)")
        return 1
    try:
        modeller = kurulu_modeller()
    except Exception as e:
        print(f"Ollama'ya ulaşılamadı ({type(e).__name__}). Ollama'yı açıp tekrar çalıştır.")
        return 1
    temel = Ayar.yukle(Path("yok"))  # önceki seçimden bağımsız başla
    if temel.embed_model not in modeller:
        print(f"Gömme modeli yok: ollama pull {temel.embed_model}")
        return 1
    istenen = [m.strip() for m in a.modeller.split(",")] if a.modeller else list(MODEL_ADAYLARI)
    adaylar = [m for m in istenen if m in modeller]
    if not adaylar and not a.sadece_erisim:
        print(f"Sohbet modeli yok: ollama pull {istenen[0]}")
        return 1
    temel = replace(temel, model=adaylar[0] if adaylar else temel.model)

    yonetici = MotorYoneticisi()
    graf = yonetici._graf_yukle()
    notlar = []
    if yonetici.graf_uyarisi:
        notlar.append("Neo4j'ye ulaşılamadı; graf data/cikarim önbelleğinden okundu.")
    if not len(graf):
        notlar.append("Graf BOŞ: graf katkısı ölçülmedi. Önce python -m src.graf.ingest --sirket hepsi.")
    print(f"{len(sayfalar)} sayfa, grafta {len(graf)} varlık / {graf.kenar_sayisi} ilişki, modeller: {adaylar}")

    def motor_kur(ayar: Ayar) -> Motor:
        m = Motor(sayfalar, graf, ayar)
        if not m.indeks_hazirla():
            raise SystemExit("Gömme modeli çalışmadı; Ollama'yı kontrol et.")
        return m

    sorular = sorulari_oku()
    gel, ayr = bol(sorular)
    kaynaklar = {sid: s.metin for sid, s in sayfalar.items()}

    print("\n1) Arama ayarları deneniyor...")
    tarama = erisim_taramasi(motor_kur, temel, gel)
    for puan, ay in tarama[:5]:
        print(f"  tüm kanıt %{puan['tam'] * 100:.0f}  kanıt %{puan['kanit'] * 100:.0f}  "
              f"parça={ay.parca_boyu}x{ay.k} graf={ay.graf} gömme={ay.yogun} ikinci={ay.ikinci_sicrama}")
    if a.sadece_erisim:
        return 0

    motorlar: dict[int, Motor] = {}

    def motor_al(ayar: Ayar) -> Motor:
        if ayar.parca_boyu not in motorlar:
            motorlar[ayar.parca_boyu] = motor_kur(ayar)
        motorlar[ayar.parca_boyu].ayar = ayar
        return motorlar[ayar.parca_boyu]

    denemeler: list[dict] = []
    sure_doldu = lambda: (time.monotonic() - basla) / 60 > a.sure_dk

    def dene(ad: str, ayar: Ayar) -> None:
        if denemeler and sure_doldu():
            return
        if any(x["ayar"] == ayar for x in denemeler):
            return
        m = motor_al(ayar)
        m.cevapla(gel[0]["soru"])  # ısınma: model yükleme süresi ölçüme girmesin
        o = ozetle(cevap_olc(m, gel), kaynaklar)
        denemeler.append({"ad": ad, "ayar": ayar, "ozet": o})
        print(f"  {ad:<34} F1={o['f1']:.3f}  p95={o['p95'] / 1000:.1f} sn" + (f"  hata={o['hata']}" if o["hata"] else ""),
              flush=True)

    print("\n2) Cevap üretimiyle deneniyor (geliştirme yarısı)...")
    for n, (_, ay) in enumerate(tarama[:3], 1):
        dene(f"arama-{n} {ay.parca_boyu}x{ay.k} {ay.model}", ay)
    en = en_iyi(denemeler)["ayar"]
    for m in adaylar[1:]:
        dene(f"model {m}", replace(en, model=m))
    for ad, degisim in (("daha az parça (hız)", {"k": max(3, en.k - 2), "butce": int(en.butce * 0.65)}),
                        ("daha çok parça", {"k": en.k + 2, "butce": min(8000, int(en.butce * 1.35))}),
                        ("alt soru üretimi", {"alt_soru": True}),
                        ("kanıt yoksa yeniden dene", {"tekrar_dene": True}),
                        ("gömme işlemcide", {"embed_cpu": True})):
        secili = en_iyi(denemeler)["ayar"]
        dene(ad, replace(secili, **degisim))
    secim = en_iyi(denemeler)["ayar"]
    if sure_doldu():
        notlar.append("Süre bütçesi doldu; bazı denemeler atlandı (--sure-dk ile artır).")

    print("\n3) Seçilen ayar 40 soruda ölçülüyor...")
    motor = motor_al(secim)
    motor.cevapla(gel[0]["soru"])
    graf_kayit = cevap_olc(motor, sorular, yaz=print)

    print("\n4) Karşılaştırma tabanı: vektör RAG (aynı model)...")
    indeks = vektor.Indeks.kur(vektor.sayfalari_yukle("data/ham"),
                               embed=lambda m: ollama.gom(m, secim.embed_model, secim.embed_cpu))

    def duz_uret(p: str) -> str:
        return vektor.ollama_generate_ayrintili(p, secim.model)[0]

    duz_uret("Merhaba")
    tabanlar = {"eski istem": vektor_olc(indeks, sorular, duz_uret, vektor.PROMPT),
                "kısa cevap istemi": vektor_olc(indeks, sorular, duz_uret, KISA_VEKTOR_ISTEMI)}
    ozetler = {ad: ozetle(k, {}, "vector") for ad, k in tabanlar.items()}
    for ad, o in ozetler.items():
        print(f"  vektör ({ad}): F1={o['f1']:.3f} p95={o['p95'] / 1000:.1f} sn")
    taban_adi = max(ozetler, key=lambda x: ozetler[x]["f1"])

    hatali = sum(1 for q in graf_kayit if q["graph"].get("hata"))
    if hatali == len(graf_kayit):
        print("Hiçbir soruda model cevap veremedi; sonuç dosyaları yazılmadı. Ollama kayıtlarını kontrol et.")
        return 1
    if hatali:
        notlar.append(f"{hatali} soruda model hatası oldu; bu sorular 0 puan sayıldı.")

    klasor = Path("results")
    sonuclari_yaz(klasor, sorular, graf_kayit, tabanlar[taban_adi], kaynaklar)
    _yaz_json(AYAR_YOLU, asdict(secim))

    idler = lambda kume: {s["id"] for s in kume}
    tum = {"graf": ozetle(graf_kayit, kaynaklar)}
    gel_o = ozetle([q for q in graf_kayit if q["id"] in idler(gel)], kaynaklar)
    ayr_o = ozetle([q for q in graf_kayit if q["id"] in idler(ayr)], kaynaklar)

    print("\n5) Derinlik ve önbellek deneyleri...")
    from src.api.onbellek import BellekOnbellek
    cevapla = lambda soru, derinlik=2: motor.cevapla(soru, derinlik)
    _yaz_json(klasor / "deneyler.json", {
        "model": secim.model, "soru_sayisi": len(sorular),
        "deney1": deneyler.hazir_deney1(klasor),
        "deney2": deneyler.deney2(sorular, cevapla),
        "deney3": deneyler.deney3([s["soru"] for s in sorular[:10]], cevapla, BellekOnbellek),
        "sure_dk": round((time.monotonic() - basla) / 60, 1)})

    print()
    print(rapor_yaz(klasor / "otomatik-rapor.md", secim, tum, gel_o, ayr_o, ozetler[taban_adi], denemeler,
                    taban_adi, notlar))
    print("Hedeflerin tamamı karşılandı." if hedefte(tum["graf"], ozetler[taban_adi]["f1"])
          else "Hedeflerin tamamı karşılanmadı; ayrıntı yukarıdaki tabloda ve results/otomatik-rapor.md içinde.")
    print("Seçilen ayar results/ayar.json dosyasına yazıldı. Servisleri yenile: docker compose restart "
          "graphrag-agent gateway")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
