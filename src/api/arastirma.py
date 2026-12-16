"""Araştırma geçmişi (CRUD): sorulan soru, cevap ve kullanıcı notu PostgreSQL `research_sessions` satırında saklanır.

İki gerçekleme aynı arayüzü sunar: PgDeposu (üretim) ve BellekDeposu (test ve DATABASE_URL yokken).
Her kayıt, API anahtarının sahibi kullanıcıya aittir; başkasının kaydı okunamaz, değiştirilemez, silinemez
(bulunamadı gibi davranılır, kayıt var mı yok mu belli edilmez).
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Callable

MAKS_BASLIK, MAKS_NOT = 200, 2000


class GecersizGirdi(ValueError):
    pass


def baslik_temizle(b: str | None) -> str | None:
    t = " ".join((b or "").split())
    if not t:
        return None
    if len(t) > MAKS_BASLIK:
        raise GecersizGirdi(f"Başlık en fazla {MAKS_BASLIK} karakter olabilir.")
    return t


def not_temizle(n: str | None) -> str | None:
    t = (n or "").strip()
    if len(t) > MAKS_NOT:
        raise GecersizGirdi(f"Not en fazla {MAKS_NOT} karakter olabilir.")
    return t or None


def anahtar_ozeti(api_anahtari: str) -> str:
    """Kullanıcıyı tanımlayan değer: düz anahtar hiçbir yere yazılmaz, yalnızca SHA-256 özeti."""
    return hashlib.sha256(api_anahtari.encode("utf-8")).hexdigest()


def _liste_satiri(k: dict) -> dict:
    y = k.get("result") or {}
    return {"id": k["id"], "baslik": k.get("title") or k["query_text"], "soru": k["query_text"],
            "yontem": k.get("method") or "graphrag", "derinlik": k.get("depth"),
            "guven": y.get("guven"), "atif_sayisi": len(y.get("atiflar") or []),
            "atilan_atif": y.get("atilan_atif", 0), "kanit_sayisi": y.get("kanit_sayisi", 0),
            "gecikme_ms": k.get("latency_ms"), "not_var": bool(k.get("note")),
            "tarih": _iso(k.get("started_at"))}


def _ayrinti(k: dict) -> dict:
    return {**_liste_satiri(k), "not": k.get("note") or "", "yanit": k.get("result") or {}}


def _iso(t) -> str | None:
    return t.isoformat() if isinstance(t, datetime) else t


class BellekDeposu:
    """Süreç belleğinde saklar (yeniden başlatınca silinir). Testler ve veritabansız geliştirme içindir."""

    def __init__(self, saat: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self._kayitlar: dict[str, dict] = {}
        self._kilit = threading.Lock()
        self._saat = saat

    def kullanici(self, api_anahtari: str) -> str:
        return anahtar_ozeti(api_anahtari)

    def olustur(self, kullanici: str, soru: str, yanit: dict, yontem: str, derinlik: int | None) -> dict:
        kayit = {"id": str(uuid.uuid4()), "user_id": kullanici, "query_text": soru, "title": None, "note": None,
                 "method": yontem, "depth": derinlik, "result": json.loads(json.dumps(yanit)),
                 "latency_ms": yanit.get("gecikme_ms"), "started_at": self._saat()}
        with self._kilit:
            self._kayitlar[kayit["id"]] = kayit
        return _ayrinti(kayit)

    def listele(self, kullanici: str, ara: str | None = None, sinir: int = 50, atla: int = 0) -> list[dict]:
        ara = (ara or "").strip().casefold()
        with self._kilit:
            kayitlar = [k for k in self._kayitlar.values() if k["user_id"] == kullanici
                        and (not ara or ara in k["query_text"].casefold() or ara in (k["title"] or "").casefold())]
        kayitlar.sort(key=lambda k: k["started_at"], reverse=True)
        return [_liste_satiri(k) for k in kayitlar[atla:atla + sinir]]

    def getir(self, kullanici: str, kimlik: str) -> dict | None:
        with self._kilit:
            k = self._kayitlar.get(kimlik)
            return _ayrinti(k) if k and k["user_id"] == kullanici else None

    def guncelle(self, kullanici: str, kimlik: str, baslik: str | None = None, not_: str | None = None,
                 baslik_var: bool = False, not_var: bool = False) -> dict | None:
        with self._kilit:
            k = self._kayitlar.get(kimlik)
            if not k or k["user_id"] != kullanici:
                return None
            if baslik_var:
                k["title"] = baslik
            if not_var:
                k["note"] = not_
            return _ayrinti(k)

    def sil(self, kullanici: str, kimlik: str) -> bool:
        with self._kilit:
            k = self._kayitlar.get(kimlik)
            if not k or k["user_id"] != kullanici:
                return False
            del self._kayitlar[kimlik]
            return True


KULLANICI_EKLE = ("INSERT INTO users (email, password_hash, full_name) VALUES (:email, 'api-anahtari', :ad) "
                  "ON CONFLICT (email) DO UPDATE SET email = EXCLUDED.email RETURNING id")
EKLE = ("INSERT INTO research_sessions (user_id, query_text, status, method, depth, result, latency_ms, tokens_used, "
        "finished_at) VALUES (CAST(:kullanici AS uuid), :soru, 'done', :yontem, :derinlik, CAST(:sonuc AS jsonb), "
        ":gecikme, :token, now()) RETURNING id, user_id, query_text, title, note, method, depth, result, "
        "latency_ms, started_at")
SUTUNLAR = "id, user_id, query_text, title, note, method, depth, result, latency_ms, started_at"
LISTE = (f"SELECT {SUTUNLAR} FROM research_sessions WHERE user_id = CAST(:kullanici AS uuid) "
         "AND (CAST(:ara AS text) IS NULL OR query_text ILIKE :kalip OR title ILIKE :kalip) "
         "ORDER BY started_at DESC LIMIT :sinir OFFSET :atla")
GETIR = f"SELECT {SUTUNLAR} FROM research_sessions WHERE id = CAST(:id AS uuid) AND user_id = CAST(:kullanici AS uuid)"
GUNCELLE = ("UPDATE research_sessions SET title = CASE WHEN :baslik_var THEN :baslik ELSE title END, "
            "note = CASE WHEN :not_var THEN :not_ ELSE note END "
            f"WHERE id = CAST(:id AS uuid) AND user_id = CAST(:kullanici AS uuid) RETURNING {SUTUNLAR}")
SIL = "DELETE FROM research_sessions WHERE id = CAST(:id AS uuid) AND user_id = CAST(:kullanici AS uuid) RETURNING id"


def _like_kacir(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _uuid_mi(s: str) -> bool:
    try:
        uuid.UUID(str(s))
        return True
    except ValueError:
        return False


class PgDeposu:
    """pg.sorgula(sql, params) -> satırlar (yazmayan); pg.yaz(sql, params) -> satırlar (işlemi onaylar).
    Tüm değerler bağlı parametre olarak gider (SQL'e metin birleştirilmez)."""

    def __init__(self, pg):
        self.pg = pg

    def kullanici(self, api_anahtari: str) -> str:
        oz = anahtar_ozeti(api_anahtari)
        satir = self.pg.yaz(KULLANICI_EKLE, {"email": f"anahtar-{oz[:16]}@paragoz.local", "ad": f"API anahtarı {oz[:6]}"})
        return str(satir[0]["id"])

    def olustur(self, kullanici: str, soru: str, yanit: dict, yontem: str, derinlik: int | None) -> dict:
        satir = self.pg.yaz(EKLE, {
            "kullanici": kullanici, "soru": soru, "yontem": yontem, "derinlik": derinlik,
            "sonuc": json.dumps(yanit, ensure_ascii=False), "gecikme": yanit.get("gecikme_ms"),
            "token": int(yanit.get("token_sayisi", 0) or 0)})
        return _ayrinti(self._duz(satir[0]))

    def listele(self, kullanici: str, ara: str | None = None, sinir: int = 50, atla: int = 0) -> list[dict]:
        ara = (ara or "").strip() or None
        satirlar = self.pg.sorgula(LISTE, {"kullanici": kullanici, "ara": ara, "kalip": _like_kacir(ara) if ara else None,
                                           "sinir": sinir, "atla": atla})
        return [_liste_satiri(self._duz(s)) for s in satirlar]

    def getir(self, kullanici: str, kimlik: str) -> dict | None:
        if not _uuid_mi(kimlik):
            return None
        s = self.pg.sorgula(GETIR, {"id": kimlik, "kullanici": kullanici})
        return _ayrinti(self._duz(s[0])) if s else None

    def guncelle(self, kullanici: str, kimlik: str, baslik: str | None = None, not_: str | None = None,
                 baslik_var: bool = False, not_var: bool = False) -> dict | None:
        if not _uuid_mi(kimlik):
            return None
        s = self.pg.yaz(GUNCELLE, {"id": kimlik, "kullanici": kullanici, "baslik": baslik, "baslik_var": baslik_var,
                                   "not_": not_, "not_var": not_var})
        return _ayrinti(self._duz(s[0])) if s else None

    def sil(self, kullanici: str, kimlik: str) -> bool:
        if not _uuid_mi(kimlik):
            return False
        return bool(self.pg.yaz(SIL, {"id": kimlik, "kullanici": kullanici}))

    @staticmethod
    def _duz(satir: dict) -> dict:
        d = dict(satir)
        d["id"], d["user_id"] = str(d["id"]), str(d["user_id"])
        if isinstance(d.get("result"), str):
            d["result"] = json.loads(d["result"])
        return d


def ortamdan(pg=None):
    """DATABASE_URL tanımlıysa PostgreSQL, yoksa bellek deposu (uyarı: yeniden başlatınca kayıtlar silinir)."""
    import os
    if pg is not None:
        return PgDeposu(pg)
    url = os.getenv("DATABASE_URL")
    if not url:
        return BellekDeposu()
    from .telemetri import Postgres
    return PgDeposu(Postgres(url))
