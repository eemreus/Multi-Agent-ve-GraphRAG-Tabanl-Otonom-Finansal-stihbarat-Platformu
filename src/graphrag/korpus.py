"""Sayfa metinleri ve künyeleri; cümle sınırlarını koruyan parçalar."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .metin import cumleler

GUVENILIRLIK = {"resmi": 0.95, "ajans": 0.85, "haber": 0.70, "finans_portali": 0.60, "ansiklopedi": 0.50}


@dataclass
class Sayfa:
    sid: str
    metin: str
    baslik: str = ""
    url: str = ""
    yayinci: str = ""
    erisim_tarihi: str = ""
    tur: str = "haber"

    def kunye(self) -> dict:
        return {"url": self.url, "erisim_tarihi": self.erisim_tarihi, "yayinci": self.yayinci,
                "baslik": self.baslik, "kaynak_turu": self.tur,
                "guvenilirlik": GUVENILIRLIK.get(self.tur, 0.6)}


@dataclass
class Parca:
    sid: str
    no: int
    cumle: list[str]  # her biri sayfa metninde birebir geçer

    @property
    def metin(self) -> str:
        return " ".join(self.cumle)


def kunyeleri_oku(klasor: str | Path = "data/ham") -> dict[str, dict]:
    """Sayfa metni olmasa da künyeler okunabilir (arayüzde kaynak bağlantısı için)."""
    cikti = {}
    for j in Path(klasor).glob("*/*.json"):
        try:
            k = json.loads(j.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        cikti[j.stem] = Sayfa(j.stem, "", k.get("baslik", ""), k.get("url", ""), k.get("alan_adi", ""),
                              k.get("erisim_tarihi", ""), k.get("kaynak_turu", "haber")).kunye()
    return cikti


def sayfalari_oku(klasor: str | Path = "data/ham") -> dict[str, Sayfa]:
    cikti: dict[str, Sayfa] = {}
    for t in sorted(Path(klasor).rglob("*.txt")):
        if t.name.startswith("_"):
            continue
        k: dict = {}
        j = t.with_suffix(".json")
        if j.exists():
            try:
                k = json.loads(j.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                k = {}
        cikti[t.stem] = Sayfa(t.stem, t.read_text(encoding="utf-8"), k.get("baslik", ""), k.get("url", ""),
                              k.get("alan_adi", ""), k.get("erisim_tarihi", ""), k.get("kaynak_turu", "haber"))
    return cikti


def parcala(sayfalar: dict[str, Sayfa], boy: int = 700, ortusme: int = 1) -> list[Parca]:
    """Cümleleri yaklaşık `boy` karakterlik parçalara toplar; komşu parçalar `ortusme` cümle paylaşır."""
    cikti = []
    for sid, s in sayfalar.items():
        liste = [s.metin[b:e] for b, e in cumleler(s.metin)]
        i, no = 0, 0
        while i < len(liste):
            j, uzunluk = i, 0
            while j < len(liste) and (j == i or uzunluk + len(liste[j]) <= boy):
                uzunluk += len(liste[j]) + 1
                j += 1
            cikti.append(Parca(sid, no, liste[i:j]))
            no += 1
            if j >= len(liste):
                break
            i = max(j - ortusme, i + 1)
    return cikti
