"""Bilgi grafiğinin bellekteki görünümü. Neo4j'den (ya da data/cikarim önbelleğinden) bir kez yüklenir;
varlık bağlama ve komşuluk gezintisi model çağrısı ve ağ turu olmadan yapılır."""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from src.graf.schema import normalize_name

DUGUM_SORGUSU = ("MATCH (n) WHERE n.name IS NOT NULL RETURN n.name AS ad, coalesce(n.aliases, []) AS takma, "
                 "n.ticker AS kod, labels(n)[0] AS tur, coalesce(n.source_ids, []) AS kaynaklar")
KENAR_SORGUSU = ("MATCH (a)-[r]->(b) RETURN a.name AS bas, type(r) AS tur, b.name AS son, r.evidence AS kanit, "
                 "coalesce(r.source_ids, []) AS kaynaklar, r.confidence AS guven")
# Sorularda sık geçen kısaltmalar (borsa kodu ya da halk dilindeki ad -> grafta geçebilecek ad)
KISALTMALAR = {"thy": ["turk hava yollari"], "turk hava yollari": ["thy"], "pegasus": ["pegasus hava yollari"],
               "koc holding": ["koc"], "sabanci holding": ["sabanci"]}
# Tek başına varlık sayılmayacak genel adlar
GENEL = {"holding", "sirket", "banka", "yonetim kurulu", "turkiye", "grup", "genel kurul", "kap"}


@dataclass
class Varlik:
    ad: str
    tur: str = "Company"
    adlar: set[str] = field(default_factory=set)  # normalleştirilmiş ad ve takma adlar
    kaynaklar: set[str] = field(default_factory=set)


@dataclass
class Kenar:
    bas: str
    tur: str
    son: str
    kanit: str
    kaynaklar: list[str]
    guven: float = 0.5


class BellekGraf:
    def __init__(self):
        self.varliklar: dict[str, Varlik] = {}
        self.komsular: dict[str, list[Kenar]] = defaultdict(list)
        self.ad_dizini: dict[str, set[str]] = defaultdict(set)

    def __len__(self) -> int:
        return len(self.varliklar)

    @property
    def kenar_sayisi(self) -> int:
        return sum(len(k) for k in self.komsular.values()) // 2

    def varlik_ekle(self, ad: str, tur: str = "Company", takma=(), kaynaklar=()) -> str | None:
        anahtar = normalize_name(ad or "")
        if len(anahtar) < 2:
            return None
        v = self.varliklar.setdefault(anahtar, Varlik(ad, tur))
        for t in [ad, *takma]:
            n = normalize_name(t or "")
            if len(n) >= 3 and n not in GENEL:
                v.adlar.add(n)
                self.ad_dizini[n].add(anahtar)
                for es in KISALTMALAR.get(n, []):
                    v.adlar.add(es)
                    self.ad_dizini[es].add(anahtar)
        v.kaynaklar.update(kaynaklar or ())
        return anahtar

    def kenar_ekle(self, bas: str, tur: str, son: str, kanit: str, kaynaklar, guven=0.5) -> None:
        a, b = self.varlik_ekle(bas, kaynaklar=kaynaklar), self.varlik_ekle(son, kaynaklar=kaynaklar)
        if not a or not b or a == b:
            return
        k = Kenar(a, tur, b, kanit or "", list(kaynaklar or []), float(guven or 0.5))
        self.komsular[a].append(k)
        self.komsular[b].append(k)

    @classmethod
    def neo4jden(cls, query: Callable) -> "BellekGraf":
        g = cls()
        for r in query(DUGUM_SORGUSU, {}):
            if r.get("tur") != "Metric":
                g.varlik_ekle(r["ad"], r.get("tur") or "Company",
                              list(r.get("takma") or []) + ([r["kod"]] if r.get("kod") else []), r.get("kaynaklar"))
        for r in query(KENAR_SORGUSU, {}):
            g.kenar_ekle(r.get("bas"), r.get("tur"), r.get("son"), r.get("kanit"), r.get("kaynaklar"), r.get("guven"))
        return g

    @classmethod
    def onbellekten(cls, klasor: str | Path = "data/cikarim") -> "BellekGraf":
        """Neo4j yokken: src.graf.ingest'in kaydettiği çıkarım sonuçlarından kurar."""
        g = cls()
        for f in sorted(Path(klasor).glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for e in d.get("entities", []):
                if e.get("label") != "Metric":
                    g.varlik_ekle(e.get("name"), e.get("label") or "Company",
                                  list(e.get("aliases") or []) + ([e["ticker"]] if e.get("ticker") else []), [f.stem])
            for r in d.get("relations", []):
                g.kenar_ekle(r.get("source"), r.get("type"), r.get("target"), r.get("evidence"), [f.stem],
                             r.get("confidence"))
        return g

    def bagla(self, metin: str, maks: int = 8) -> list[str]:
        """Metinde adı (ya da takma adı) geçen varlıklar. Uzun adlar önceliklidir; Türkçe ek alan son sözcük
        (ör. 'pegasusun', 'hava yollarinin') de eşleşir. Metindeki sözcük dizileri ad dizininde aranır, böylece
        süre varlık sayısıyla büyümez."""
        p = normalize_name(metin).split()
        bulunan: dict[str, int] = {}
        for i in range(len(p)):
            for n in range(1, min(8, len(p) - i) + 1):
                on, son = " ".join(p[i:i + n - 1]), p[i + n - 1]
                on = on + " " if on else ""
                # son sözcüğün kendisi ve en fazla 4 harflik eki atılmış hâlleri (en az 5 harf kalmalı)
                adaylar = [son] + [son[:boy] for boy in range(len(son) - 1, max(4, len(son) - 5), -1)]
                for a in adaylar:
                    ad = on + a
                    for anahtar in self.ad_dizini.get(ad, ()):
                        bulunan[anahtar] = max(bulunan.get(anahtar, 0), len(ad))
        return sorted(bulunan, key=lambda a: (-bulunan[a], a))[:maks]

    def komsuluk(self, anahtarlar: list[str], derinlik: int = 2, maks: int = 200) -> list[tuple[Kenar, int]]:
        """Bağlanan varlıklardan `derinlik` adım içindeki kenarlar ve kaçıncı adımda oldukları."""
        gorulen, sinir, cikti, kenar_gorulen = set(anahtarlar), list(anahtarlar), [], set()
        for adim in range(1, derinlik + 1):
            sonraki = []
            for a in sinir:
                for k in self.komsular.get(a, []):
                    if id(k) not in kenar_gorulen:
                        kenar_gorulen.add(id(k))
                        cikti.append((k, adim))
                    for u in (k.bas, k.son):
                        # çok bağlantılı düğümden (hub) ileri gitmek aramayı gürültüye boğar
                        if u not in gorulen and len(self.komsular.get(u, [])) <= 60:
                            gorulen.add(u)
                            sonraki.append(u)
            sinir = sonraki
            if len(cikti) >= maks:
                break
        return cikti[:maks]
