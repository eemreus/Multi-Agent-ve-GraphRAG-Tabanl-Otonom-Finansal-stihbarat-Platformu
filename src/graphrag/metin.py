"""Türkçe metin işleme: sözcükleştirme, cümleye bölme, BM25. Saf Python, model gerektirmez."""
from __future__ import annotations

import math
import re
from collections import Counter

_TR = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})
_DURAK = set("acaba ama ancak bir bu da de diye en gibi gore hangi hem her icin ile ise kac kacta kadar ki kim kimdir "
             "kimler mi mu ne nedir nasil olan olarak oldugu once sonra ve veya ya yani daha cok midir nelerdir".split())
# Türkçe'de ilk 5 harfi gövde saymak (F5) arama için iyi bir yaklaşık çözümdür (Can ve ark., 2008).
GOVDE = 5


def kucult(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower().translate(_TR)


def sozcukler(metin: str) -> list[str]:
    """Arama için gövdelenmiş sözcükler. Sayılar kırpılmaz; kesme işaretinden sonraki ekler atılır."""
    metin = re.sub(r"[’'](\w{1,6})\b", " ", metin)
    cikti = []
    for w in re.findall(r"[a-z0-9]+", kucult(metin)):
        if w in _DURAK or (len(w) < 2 and not w.isdigit()):
            continue
        cikti.append(w if w[0].isdigit() else w[:GOVDE])
    return cikti


_KISALTMA = re.compile(r"(?:\b(?:Prof|Dr|Doç|Av|Sn|No|St|vb|vs|bkz|yy|örn|Inc|Ltd|Şti|Co)|\b[A-ZÇĞİÖŞÜ])\.$")


def cumleler(metin: str, maks: int = 420) -> list[tuple[int, int]]:
    """Cümlelerin (başlangıç, bitiş) konumları. Metin aynen korunur: metin[b:s] kaynakta birebir bulunur.
    Tablo satırları ve satır sonları ayrı cümle sayılır; çok uzun cümle sözcük sınırında bölünür."""
    sinirlar, bas = [], 0
    for m in re.finditer(r"\n+|[.!?]+[\"”’)]*(?=\s+[\"“(A-ZÇĞİÖŞÜ0-9%|])", metin):
        son = m.end()
        if "\n" not in m.group(0) and _KISALTMA.search(metin[max(bas, m.start() - 12):m.start() + 1]):
            continue
        sinirlar.append((bas, son))
        bas = son
    sinirlar.append((bas, len(metin)))
    cikti = []
    for b, s in sinirlar:
        while b < s and metin[b].isspace():
            b += 1
        while s > b and metin[s - 1].isspace():
            s -= 1
        while s - b > maks:
            kes = metin.rfind(" ", b + maks // 2, b + maks)
            kes = kes if kes > b else b + maks
            cikti.append((b, kes))
            b = kes + 1 if metin[kes] == " " else kes
        if s - b >= 3:
            cikti.append((b, s))
    return cikti


class BM25:
    def __init__(self, belgeler: list[list[str]], k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in belgeler]
        self.boy = [len(d) for d in belgeler]
        self.ort = (sum(self.boy) / len(self.boy)) if belgeler else 1.0
        df: Counter = Counter(t for c in self.tf for t in c)
        n = len(belgeler)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.ters: dict[str, list[int]] = {}
        for i, c in enumerate(self.tf):
            for t in c:
                self.ters.setdefault(t, []).append(i)

    def skorla(self, sorgu: list[str]) -> dict[int, float]:
        skor: dict[int, float] = {}
        for t in set(sorgu):
            for i in self.ters.get(t, []):
                f = self.tf[i][t]
                payda = f + self.k1 * (1 - self.b + self.b * self.boy[i] / self.ort)
                skor[i] = skor.get(i, 0.0) + self.idf[t] * f * (self.k1 + 1) / payda
        return skor

    def sirala(self, sorgu: list[str], n: int = 20) -> list[int]:
        s = self.skorla(sorgu)
        return sorted(s, key=lambda i: (-s[i], i))[:n]
