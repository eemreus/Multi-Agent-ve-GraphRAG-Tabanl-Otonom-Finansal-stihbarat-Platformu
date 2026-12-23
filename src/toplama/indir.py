"""Sayfa metinlerini geri getirir. Metinler telif nedeniyle depoda yoktur; yalnızca künyeler (adres, erişim tarihi,
metin özeti) vardır.

  python -m src.toplama.indir                  # künyelerdeki adresleri yeniden indirir
  python -m src.toplama.indir --zip veri.zip   # ekip arkadaşından alınan sayfa arşivini açar (birebir aynı metin)

Yeniden indirilen sayfa zamanla değişmiş olabilir. Her sayfanın metin özeti künyedekiyle karşılaştırılır ve sonuç
açıkça yazılır: ölçümlerin karşılaştırılabilir olması için arşivden (--zip) kurmak daha güvenlidir."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import zipfile
from pathlib import Path

HAM = Path("data/ham")
SIRKETLER = ("KCHOL", "PGSUS", "SAHOL", "THYAO")
_DOSYA = re.compile(r"(?:^|/)(KCHOL|PGSUS|SAHOL|THYAO)/([0-9a-f]{12})\.(txt|html|json)$")


def ozet(metin: str) -> str:
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def zipten(yol: Path, ham: Path = HAM) -> int:
    """Arşivden yalnızca <ŞİRKET>/<kimlik>.txt|html dosyalarını alır (arşivdeki başka yollar yazılmaz).
    Depodaki künyelerin üstüne yazılmaz; depoda olmayan künyeler eklenir."""
    sayi = 0
    with zipfile.ZipFile(yol) as z:
        for ad in z.namelist():
            m = _DOSYA.search(ad.replace("\\", "/"))
            if not m:
                continue
            hedef = ham / m[1] / f"{m[2]}.{m[3]}"
            if m[3] == "json" and hedef.exists():
                continue
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_bytes(z.read(ad))
            sayi += m[3] == "txt"
    return sayi


def indir(ham: Path = HAM, cek=None, cikar=None, bekleme: float = 1.0, yenile: bool = False) -> dict[str, list[str]]:
    """Künyesi olup metni olmayan sayfaları indirir. Sonuç: durum -> sayfa kimlikleri."""
    if cek is None or cikar is None:
        import trafilatura

        from .toplayici import cek_yedekli
        cek = cek or cek_yedekli
        cikar = cikar or (lambda h, url: trafilatura.extract(h, url=url, include_comments=False,
                                                             favor_precision=True))
    from .toplayici import MIN_METIN
    sonuc: dict[str, list[str]] = {"ayni": [], "degismis": [], "alinamadi": [], "vardi": []}
    for j in sorted(ham.glob("*/*.json")):
        txt = j.with_suffix(".txt")
        if txt.exists() and not yenile:
            sonuc["vardi"].append(j.stem)
            continue
        k = json.loads(j.read_text(encoding="utf-8"))
        durum, govde = cek(k["url"])
        metin = cikar(govde, k["url"]) if durum == "ok" else None
        if not metin or len(metin) < MIN_METIN:
            sonuc["alinamadi"].append(j.stem)
            print(f"  alınamadı ({durum}): {k['url']}", flush=True)
        else:
            txt.write_text(metin, encoding="utf-8")
            sonuc["ayni" if ozet(metin) == k.get("metin_sha256") else "degismis"].append(j.stem)
            print(f"  indirildi: {k['url'][:90]}", flush=True)
        time.sleep(bekleme)
    return sonuc


def kanit_kapsami(kok: Path = Path(".")) -> tuple[int, int, list[str]]:
    """Test setinin kanıt cümlelerinden kaçı indirilen metinlerde birebir geçiyor. (bulunan, toplam, eksikler)"""
    import csv
    bos = re.compile(r"\s+")
    bulunan, toplam, eksik = 0, 0, []
    with (kok / "data/test_seti/sorular.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            for n in "123":
                if not r.get(f"kanit_{n}"):
                    continue
                toplam += 1
                dosya = next((kok / "data/ham").glob(f"*/{r[f'kaynak_{n}']}.txt"), None)
                if dosya and bos.sub(" ", r[f"kanit_{n}"]).strip().lower() in \
                        bos.sub(" ", dosya.read_text(encoding="utf-8")).lower():
                    bulunan += 1
                else:
                    eksik.append(f"{r['no']}: {r[f'kaynak_{n}']}")
    return bulunan, toplam, eksik


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", type=Path, help="sayfa arşivi (.zip)")
    ap.add_argument("--yenile", action="store_true", help="metni olan sayfaları da yeniden indir")
    a = ap.parse_args(argv)
    if a.zip:
        print(f"Arşivden {zipten(a.zip)} sayfa metni açıldı.")
    else:
        s = indir(yenile=a.yenile)
        print(f"\nAynı: {len(s['ayni'])}  Değişmiş: {len(s['degismis'])}  Alınamayan: {len(s['alinamadi'])}  "
              f"Zaten vardı: {len(s['vardi'])}")
        if s["degismis"]:
            print("Değişmiş sayfalar künyedeki metinle birebir aynı değil; ölçüm sonuçları eskisiyle tam "
                  "karşılaştırılamaz.")
    bulunan, toplam, eksik = kanit_kapsami()
    print(f"Test seti kanıt cümleleri: {bulunan}/{toplam} metinlerde bulundu.")
    for e in eksik[:20]:
        print("  eksik kanıt:", e)
    var = sum(1 for _ in HAM.glob("*/*.txt"))
    print(f"data/ham altında {var} sayfa metni var.")
    return 0 if var else 1


if __name__ == "__main__":
    raise SystemExit(main())
