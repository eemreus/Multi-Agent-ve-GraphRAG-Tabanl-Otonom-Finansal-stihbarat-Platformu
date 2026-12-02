"""Bilgi grafiği görünümü için Neo4j sorgusu. Saf Python (query: cypher, parametre -> satırlar), Neo4j'siz test edilir."""
from __future__ import annotations

from typing import Callable

from src.graphrag.pipeline import derinlik_sinirla

MAKS_SINIR = 200
_DONUS = ("RETURN startNode(r).id AS aid, coalesce(startNode(r).name, startNode(r).id) AS ad, "
          "labels(startNode(r))[0] AS atur, type(r) AS rel, endNode(r).id AS bid, "
          "coalesce(endNode(r).name, endNode(r).id) AS bad, labels(endNode(r))[0] AS btur, "
          "r.confidence AS guven, r.source_ids AS kaynaklar, r.evidence AS kanit")


def graf_sorgusu(ara: str, derinlik: int) -> str:
    """Arama boşsa en güvenilir ilişkiler; doluysa adı eşleşen düğümlerin çevresi (derinlik 1-3).
    Derinlik Cypher'da sayı olarak yazıldığı için önce derinlik_sinirla ile tamsayıya sıkıştırılır."""
    if not ara:
        return f"MATCH ()-[r]->() WITH r ORDER BY r.confidence DESC LIMIT $sinir {_DONUS}"
    d = derinlik_sinirla(derinlik)
    return ("MATCH (s) WHERE toLower(coalesce(s.name, '')) CONTAINS $ara WITH s LIMIT 10 "
            f"MATCH p=(s)-[*1..{d}]-(x) UNWIND relationships(p) AS r WITH DISTINCT r LIMIT $sinir {_DONUS}")


def graf_getir(query: Callable, ara: str = "", derinlik: int = 1, sinir: int = 80) -> dict:
    ara = " ".join((ara or "").split()).casefold()[:60]
    sinir = max(1, min(MAKS_SINIR, int(sinir)))
    satirlar = query(graf_sorgusu(ara, derinlik), {"ara": ara, "sinir": sinir})
    dugumler: dict[str, dict] = {}
    iliskiler = []
    for r in satirlar:
        for kimlik, ad, tur in ((r["aid"], r["ad"], r["atur"]), (r["bid"], r["bad"], r["btur"])):
            dugumler.setdefault(kimlik, {"id": kimlik, "ad": ad, "tur": tur})
        iliskiler.append({"kaynak": r["aid"], "hedef": r["bid"], "tur": r["rel"], "guven": r.get("guven"),
                          "sayfalar": list(r.get("kaynaklar") or []), "kanit": (r.get("kanit") or "")[:300]})
    return {"dugumler": list(dugumler.values()), "iliskiler": iliskiler}
