"""REQ-04: kaynaklar arası olası sayısal çelişki ve düşük güvenilirlik uyarısı. Model çağrısı yapmaz.

Bu bir sezgisel denetimdir: aynı konudan söz eden iki farklı kaynağın aynı birimde farklı değer vermesini yakalar.
Farkın tarihten mi gerçek çelişkiden mi geldiğine karar vermez; iki cümleyi ve tarihlerini kullanıcıya gösterir."""
from __future__ import annotations

import re

from .metin import kucult, sozcukler

_SAYI = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"
_PARA = re.compile(rf"({_SAYI})\s*(milyar|milyon|bin)?\s*(dolar|lira|tl|euro|avro)\b")
_YUZDE = re.compile(rf"(?:%|yuzde\s*)\s*({_SAYI})")
_ADET = re.compile(rf"({_SAYI})\s*(?:adet\s*)?(ucak|sube|calisan|ulke|nokta)")
_CARPAN = {None: 1, "": 1, "bin": 1e3, "milyon": 1e6, "milyar": 1e9}
_BIRIM = {"tl": "lira", "avro": "euro"}


def _sayi(x: str) -> float:
    return float(x.replace(".", "").replace(",", "."))


def degerler(cumle: str) -> list[tuple[str, float]]:
    """Cümledeki (birim, değer) çiftleri."""
    m = kucult(cumle)
    cikti = [(_BIRIM.get(b, b), _sayi(s) * _CARPAN[c]) for s, c, b in _PARA.findall(m)]
    cikti += [("yuzde", _sayi(s)) for s in _YUZDE.findall(m)]
    cikti += [(b, _sayi(s)) for s, b in _ADET.findall(m)]
    return cikti


def _ayni(a: float, b: float) -> bool:
    return abs(a - b) <= 0.005 * max(abs(a), abs(b), 1e-9)


def celiskiler(soru: str, cevap: str, cumleler: list[tuple[str, str]], maks: int = 2) -> list[dict]:
    """cumleler: (sayfa_id, cümle). Yalnızca soruyla ilgili cümleler karşılaştırılır. Uyarı, soru çelişkiyi
    soruyorsa ya da cevap çelişen değerlerden birini içeriyorsa üretilir (gürültüyü azaltmak için)."""
    q = set(sozcukler(soru))
    soruluyor = "celiski" in kucult(soru)
    cevap_degerleri = degerler(cevap)
    adaylar = []
    for sid, c in cumleler:
        d = degerler(c)
        k = set(sozcukler(c))
        if d and len(k & q) >= 2:
            adaylar.append((sid, c, k, d, len(k & q)))
    adaylar.sort(key=lambda a: -a[4])
    cikti, gorulen = [], set()
    for i, (s1, c1, k1, d1, _) in enumerate(adaylar):
        for s2, c2, k2, d2, _ in adaylar[i + 1:]:
            if s1 == s2 or len({w for w in k1 & k2 if not w[0].isdigit()}) < 3:
                continue
            for birim, v1 in d1:
                digerleri = [v for b, v in d2 if b == birim]
                # ikinci cümle aynı değeri de veriyorsa çelişki yoktur
                if not digerleri or any(_ayni(v1, v) for v in digerleri) or birim in gorulen:
                    continue
                if not soruluyor and not any(b == birim and (_ayni(v, v1) or any(_ayni(v, x) for x in digerleri))
                                             for b, v in cevap_degerleri):
                    continue
                gorulen.add(birim)
                cikti.append({"tur": "celiski", "mesaj": "Kaynaklar aynı konuda farklı değer veriyor. Fark tarih ya da "
                                                        "dönemden kaynaklanıyor olabilir; iki cümleyi karşılaştırın.",
                              "ornekler": [{"source_id": s1, "quote": c1}, {"source_id": s2, "quote": c2}]})
                if len(cikti) >= maks:
                    return cikti
    return cikti


def guvenilirlik_uyarisi(atiflar: list[dict]) -> list[dict]:
    puanlar = [a["guvenilirlik"] for a in atiflar if a.get("guvenilirlik") is not None]
    if puanlar and max(puanlar) < 0.65:
        return [{"tur": "dusuk_guvenilirlik", "mesaj": "Cevap yalnızca güvenilirliği düşük türde kaynaklara "
                                                       "(ansiklopedi ya da finans portalı) dayanıyor."}]
    return []


def dogrulanamayan_sayilar(cevap: str, baglam: str) -> list[str]:
    """Cevapta olup modele verilen metinde hiç geçmeyen sayılar (olası uydurma)."""
    def sayilar(x: str) -> set[str]:
        return {s.replace(".", "").replace(",", ".").rstrip("0").rstrip(".") if "," in s else s.replace(".", "")
                for s in re.findall(_SAYI, x)}
    return sorted(sayilar(cevap) - sayilar(baglam))
