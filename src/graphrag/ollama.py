"""Ollama istemcisi: model bellekte tutulur, geçici hatada yeniden denenir, zaman aşımı sınırlıdır."""
from __future__ import annotations

import os
import time

import requests

GECICI = (requests.ConnectionError,)
_oturum = requests.Session()


def url() -> str:
    return os.getenv("OLLAMA_URL", "http://localhost:11434")


def _post(yol: str, govde: dict, zaman_asimi: float, deneme: int = 3) -> dict:
    """Bağlantı hatasında ve 5xx yanıtta kısa aralıklarla yeniden dener. Zaman aşımı tekrarlanmaz
    (aynı süre yeniden beklenirdi)."""
    for i in range(deneme):
        try:
            r = _oturum.post(f"{url()}{yol}", json=govde, timeout=zaman_asimi)
            if r.status_code >= 500 and i < deneme - 1:
                time.sleep(0.5 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.Timeout:
            raise
        except GECICI:
            if i == deneme - 1:
                raise
            time.sleep(0.5 * (i + 1))
    raise RuntimeError("erişilemez")


def uret(prompt: str, model: str, num_ctx: int = 4096, num_predict: int = 160,
         zaman_asimi: float | None = None) -> tuple[str, int, int]:
    """(cevap, girdi tokenı, çıktı tokenı)."""
    d = _post("/api/generate", {
        "model": model, "prompt": prompt, "stream": False, "format": "json",
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
        "options": {"temperature": 0, "seed": 7, "num_ctx": num_ctx, "num_predict": num_predict},
    }, zaman_asimi or float(os.getenv("OLLAMA_TIMEOUT_SN", "120")))
    return d.get("response", ""), int(d.get("prompt_eval_count") or 0), int(d.get("eval_count") or 0)


def gom(metinler: list[str], model: str, cpu: bool = False, batch: int = 16) -> list[list[float]]:
    """Gömme vektörleri. cpu=True: gömme modeli ekran kartına yüklenmez (8 GB kartta iki modelin birbirini
    bellekten atmasını önler)."""
    cikti: list[list[float]] = []
    for i in range(0, len(metinler), batch):
        govde = {"model": model, "input": metinler[i:i + batch], "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "30m")}
        if cpu:
            govde["options"] = {"num_gpu": 0}
        cikti.extend(_post("/api/embed", govde, 300)["embeddings"])
    return cikti
