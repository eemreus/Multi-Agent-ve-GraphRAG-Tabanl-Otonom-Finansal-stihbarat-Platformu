""".env dosyasını okur ve zorunlu gizli değerleri verir. Kodda hazır parola yoktur."""
from __future__ import annotations

import os
from pathlib import Path


def env_yukle(yol: str | Path = ".env") -> None:
    """KEY=DEĞER satırlarını ortama ekler. Ortamda zaten tanımlı (boş olmayan) değerin üstüne yazmaz."""
    p = Path(yol)
    if not p.exists():
        return
    for satir in p.read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        ad, deger = satir.split("=", 1)
        ad, deger = ad.strip(), deger.strip().strip('"').strip("'")
        if ad and not os.environ.get(ad):
            os.environ[ad] = deger


def gizli(ad: str) -> str:
    env_yukle()
    deger = os.environ.get(ad, "")
    if not deger:
        raise RuntimeError(f"{ad} tanımlı değil. Proje klasöründeki .env dosyasına ekleyin (kur.ps1 kendisi üretir).")
    return deger


def neo4j_ayarlari() -> tuple[str, str, str]:
    parola = gizli("NEO4J_PASSWORD")
    return os.getenv("NEO4J_URI", "bolt://localhost:7687"), os.getenv("NEO4J_USER", "neo4j"), parola
