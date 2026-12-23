"""GraphRAG v2: hibrit erişim (BM25 + gömme + graf) ve tek model çağrısıyla cümle numaralı atıf.

Fark (src/graphrag/pipeline.py'ye göre):
- Varlık bulmak için model çağrılmaz; adlar grafın ad dizininden eşleştirilir.
- Arama yalnızca graf sayfalarında değil tüm korpusta yapılır; graf, sıralamaya katkı veren bir yoldur.
- İki/üç adımlı sorular için komşu varlık adları ve ilk turda bulunan parçalardaki varlıklar sorguya eklenir.
- Model alıntıyı yazmaz, cümle numarası verir; alıntıyı kod kaynaktan aynen kopyalar.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Callable

from . import celiski, ollama
from .bellek_graf import BellekGraf
from .korpus import Parca, Sayfa, parcala
from .metin import BM25, kucult, sozcukler
from .pipeline import KANIT_YOK, Sonuc, _json, derinlik_sinirla

log = logging.getLogger(__name__)
AYAR_YOLU = Path("results/ayar.json")


@dataclass
class Ayar:
    model: str = "llama3.1:8b"
    embed_model: str = "bge-m3"
    k: int = 6                     # modele verilen parça sayısı
    butce: int = 4500              # pasajların toplam karakter sınırı (hız)
    parca_boyu: int = 700
    sayfa_basi: int = 2            # bir sayfadan en fazla kaç parça (çok adımlı sorular için çeşitlilik)
    bm25: bool = True
    yogun: bool = True             # gömme benzerliği
    graf: bool = True              # bağlanan varlıkların graf komşuluğundaki sayfalar
    ikinci_sicrama: bool = True    # ilk turdaki varlıklarla ikinci arama
    iliski: int = 4                # isteme eklenen graf ilişkisi sayısı
    num_ctx: int = 4096
    num_predict: int = 160
    embed_cpu: bool = False
    alt_soru: bool = False         # soruyu önce alt aramalara böl (ek model çağrısı: daha yavaş)
    tekrar_dene: bool = False      # "Kanıt yok" gelirse daha geniş bağlamla bir kez daha

    @classmethod
    def yukle(cls, yol: str | Path = AYAR_YOLU) -> "Ayar":
        """Varsayılan < results/ayar.json (otomatik deneyin seçtiği) < boş olmayan ortam değişkeni."""
        a = cls()
        try:
            if Path(yol).exists():
                veri = json.loads(Path(yol).read_text(encoding="utf-8"))
                for f in fields(cls):
                    if f.name in veri:
                        setattr(a, f.name, veri[f.name])
        except (OSError, ValueError) as e:
            log.warning("ayar dosyası okunamadı, varsayılanlar kullanılıyor: %s", type(e).__name__)
        a.model = os.getenv("OLLAMA_MODEL") or a.model
        a.embed_model = os.getenv("OLLAMA_EMBED_MODEL") or a.embed_model
        if os.getenv("OLLAMA_EMBED_CPU"):
            a.embed_cpu = os.getenv("OLLAMA_EMBED_CPU") == "1"
        return a

    def etiket(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:10]


ISTEM = """Sen finansal araştırma asistanısın. Yalnızca aşağıdaki numaralı cümlelere dayanarak soruyu cevapla.
Kurallar:
- Cevap yalnızca sorulan bilgi olsun: ad, sayı, tarih ya da kısa ifade. Soruyu tekrar etme, açıklama ekleme.
- Sayı ve adları cümlelerdeki gibi yaz. Birden fazla şey soruluyorsa hepsini "; " ile ayır.
- Cevap için birkaç cümleyi zincirleme birleştirmen gerekebilir.
- Soru çelişki soruyorsa: "Evet: <birinci kaynağın dediği>; <diğerinin dediği>" ya da "Hayır" diye başla.
- Cümlelerde cevap yoksa cevap "Kanıt yok" olsun.
SADECE JSON döndür: {{"cevap": "...", "dayanak": [kullandığın cümle numaraları]}}

CÜMLELER:
{baglam}

GRAF İLİŞKİLERİ (yalnızca yol gösterir, numarası yoktur):
{iliskiler}

SORU: {soru}"""

ALT_SORU_ISTEMI = """Aşağıdaki soruyu cevaplamak için arama motoruna yazılacak en fazla 3 kısa Türkçe arama ifadesi üret.
SADECE JSON döndür: {{"aramalar": ["..."]}}
SORU: {soru}"""


def _nokta(a, b) -> float:
    return math.sumprod(a, b) if hasattr(math, "sumprod") else sum(x * y for x, y in zip(a, b))


def _birim(v: list[float]) -> list[float]:
    n = math.sqrt(_nokta(v, v)) or 1.0
    return [x / n for x in v]


class Motor:
    """gom(metinler) -> vektörler ve uret(istem) -> (metin, girdi_token, cikti_token) dışarıdan verilir;
    testler Ollama olmadan çalışır."""

    def __init__(self, sayfalar: dict[str, Sayfa], graf: BellekGraf, ayar: Ayar | None = None,
                 gom: Callable | None = None, uret: Callable | None = None,
                 onbellek: str | Path | None = "results"):
        self.sayfalar, self.graf = sayfalar, graf
        self.ayar = ayar or Ayar.yukle()
        a = self.ayar
        # self.ayar her çağrıda okunur: otomatik deney aynı motor üzerinde ayarı değiştirebilir
        self._gom = gom or (lambda m: ollama.gom(m, self.ayar.embed_model, self.ayar.embed_cpu))
        self._uret = uret or (lambda p: ollama.uret(p, self.ayar.model, self.ayar.num_ctx, self.ayar.num_predict))
        self.parcalar = parcala(sayfalar, a.parca_boyu)
        basliklar = {sid: s.baslik for sid, s in sayfalar.items()}
        self.bm25 = BM25([sozcukler(f"{basliklar[p.sid]} {p.metin}") for p in self.parcalar])
        self.parca_varliklari = [set(graf.bagla(p.metin, 30)) for p in self.parcalar]
        self.vektorler: list | None = None
        self.gomme_hatasi = False
        self.onbellek = Path(onbellek) if onbellek else None
        self._soru_vektoru: dict[str, list[float]] = {}

    # ---- erişim ----

    def indeks_hazirla(self) -> bool:
        """Parça vektörlerini hesaplar (diskte saklanır). Gömme modeli yoksa BM25 ve grafla devam edilir."""
        if not self.ayar.yogun:
            return True
        if self.vektorler is not None:
            return True
        metinler = [f"{self.sayfalar[p.sid].baslik}\n{p.metin}" for p in self.parcalar]
        anahtarlar = [hashlib.sha1(m.encode()).hexdigest() for m in metinler]
        ad = re.sub(r"[^a-z0-9]+", "-", self.ayar.embed_model.lower())
        yol = self.onbellek / f"motor-gomme-{ad}-{self.ayar.parca_boyu}.json" if self.onbellek else None
        eski: dict = {}
        try:
            if yol and yol.exists():
                eski = json.loads(yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            eski = {}
        eksik = [i for i, k in enumerate(anahtarlar) if k not in eski]
        try:
            if eksik:
                for i, v in zip(eksik, self._gom([metinler[i] for i in eksik])):
                    eski[anahtarlar[i]] = [round(x, 6) for x in _birim(v)]
        except Exception as e:
            log.warning("gömme modeli kullanılamıyor, sözcük araması ve graf ile devam: %s", type(e).__name__)
            self.gomme_hatasi = True
            return False
        if yol and eksik:
            try:
                yol.parent.mkdir(parents=True, exist_ok=True)
                yol.write_text(json.dumps({k: eski[k] for k in anahtarlar}), encoding="utf-8")
            except OSError as e:
                log.warning("vektör önbelleği yazılamadı: %s", type(e).__name__)
        self.vektorler = [eski[k] for k in anahtarlar]
        self.gomme_hatasi = False
        return True

    def _yogun_sirala(self, soru: str, n: int = 30) -> list[int]:
        if not self.indeks_hazirla() or self.vektorler is None:
            return []
        try:
            q = self._soru_vektoru.get(soru) or _birim(self._gom([soru])[0])
        except Exception as e:
            log.warning("soru vektörlenemedi: %s", type(e).__name__)
            self.gomme_hatasi = True
            return []
        if len(self._soru_vektoru) > 512:
            self._soru_vektoru.clear()
        self._soru_vektoru[soru] = q
        skor = [_nokta(q, v) for v in self.vektorler]
        return sorted(range(len(skor)), key=lambda i: -skor[i])[:n]

    def _graf_sirala(self, q: list[str], bagli: list[str], derinlik: int) -> tuple[list[int], list]:
        kenarlar = self.graf.komsuluk(bagli, derinlik)
        qk = set(q)
        ilgili = sorted(kenarlar, key=lambda ka: (-len(qk & set(sozcukler(f"{ka[0].bas} {ka[0].son} {ka[0].kanit}"))),
                                                  ka[1], -ka[0].guven))
        agirlik: dict[str, float] = {}
        for k, adim in ilgili[:40]:
            ortak = len(qk & set(sozcukler(k.kanit)))
            for sid in k.kaynaklar:
                agirlik[sid] = max(agirlik.get(sid, 0), (1 + ortak) / adim)
        if not agirlik:
            return [], ilgili
        bm = self.bm25.skorla(q)
        adaylar = [i for i, p in enumerate(self.parcalar) if p.sid in agirlik]
        adaylar.sort(key=lambda i: -(bm.get(i, 0.0) + agirlik[self.parcalar[i].sid]))
        return adaylar[:30], ilgili

    @staticmethod
    def _birlestir(listeler: list[tuple[float, list[int]]], k: int = 60) -> list[int]:
        """Karşılıklı sıra birleştirme (RRF)."""
        skor: dict[int, float] = {}
        for agirlik, liste in listeler:
            for sira, i in enumerate(liste):
                skor[i] = skor.get(i, 0.0) + agirlik / (k + sira + 1)
        return sorted(skor, key=lambda i: (-skor[i], i))

    def ara(self, soru: str, derinlik: int = 2, ek_aramalar: list[str] | None = None,
            k: int | None = None, butce: int | None = None) -> tuple[list[Parca], list]:
        """(seçilen parçalar, ilgili graf kenarları). Model çağırmaz (yalnızca gömme)."""
        a = self.ayar
        k, butce = k or a.k, butce or a.butce
        q = sozcukler(soru)
        bagli = self.graf.bagla(soru)
        listeler: list[tuple[float, list[int]]] = []
        if a.bm25:
            listeler.append((1.0, self.bm25.sirala(q, 30)))
        if a.yogun:
            listeler.append((1.0, self._yogun_sirala(soru)))
        for ek in ek_aramalar or []:
            listeler.append((0.7, self.bm25.sirala(sozcukler(ek), 15)))
        kenarlar: list = []
        if a.graf and bagli:
            graf_listesi, kenarlar = self._graf_sirala(q, bagli, derinlik_sinirla(derinlik))
            listeler.append((0.8, graf_listesi))
        ilk = self._birlestir(listeler)
        if a.ikinci_sicrama:
            # ilk turda bulunan parçalardaki, soruda geçmeyen varlıklar: zincirin sıradaki halkası
            sayac: dict[str, float] = {}
            for sira, i in enumerate(ilk[:5]):
                for v in self.parca_varliklari[i] - set(bagli):
                    sayac[v] = sayac.get(v, 0) + 1 / (1 + sira)
            for v, _ in sorted(sayac.items(), key=lambda x: (-x[1], x[0]))[:3]:
                sorgu = [w for w in q if w not in set(sozcukler(" ".join(self.graf.varliklar[x].ad for x in bagli)))]
                listeler.append((0.35, self.bm25.sirala(sorgu + sozcukler(self.graf.varliklar[v].ad), 10)))
            ilk = self._birlestir(listeler)
        secilen, sayfa_sayisi, toplam = [], {}, 0
        for i in ilk:
            p = self.parcalar[i]
            if sayfa_sayisi.get(p.sid, 0) >= a.sayfa_basi:
                continue
            boy = len(p.metin)
            if secilen and toplam + boy > butce:
                continue
            secilen.append(p)
            sayfa_sayisi[p.sid] = sayfa_sayisi.get(p.sid, 0) + 1
            toplam += boy
            if len(secilen) >= k:
                break
        return secilen, kenarlar

    # ---- cevap ----

    def _baglam(self, parcalar: list[Parca]) -> tuple[str, list[tuple[str, str]]]:
        satirlar, cumleler, goruldu = [], [], set()
        for p in parcalar:
            s = self.sayfalar[p.sid]
            tarih = s.erisim_tarihi[:10]
            satirlar.append(f"# {s.baslik or s.yayinci or p.sid} ({s.yayinci}, erişim {tarih})")
            for c in p.cumle:
                if (p.sid, c) in goruldu:
                    continue
                goruldu.add((p.sid, c))
                cumleler.append((p.sid, c))
                satirlar.append(f"[{len(cumleler)}] {c}")
        return "\n".join(satirlar), cumleler

    def _sor_model(self, soru: str, parcalar: list[Parca], kenarlar: list, sayac: list[int]):
        baglam, cumleler = self._baglam(parcalar)
        iliskiler = "\n".join(
            f"- {self.graf.varliklar[k.bas].ad} {k.tur} {self.graf.varliklar[k.son].ad}"
            for k, _ in kenarlar[: self.ayar.iliski]) or "(yok)"
        ham, girdi, cikti = self._uret(ISTEM.format(baglam=baglam, iliskiler=iliskiler, soru=soru))
        sayac[0] += girdi
        sayac[1] += cikti
        cevap, dayanak = cevap_ayikla(ham)
        return cevap, dayanak, cumleler, f"{baglam}\n{iliskiler}"

    def _atif(self, sid: str, quote: str, **ek) -> dict:
        return {"source_id": sid, "quote": quote, **self.sayfalar[sid].kunye(), **ek}

    def cevapla(self, soru: str, derinlik: int = 2) -> Sonuc:
        t0 = time.perf_counter()
        sayac = [0, 0]
        ek: list[str] = []
        if self.ayar.alt_soru:
            ham, g, c = self._uret(ALT_SORU_ISTEMI.format(soru=soru))
            sayac[0] += g
            sayac[1] += c
            try:
                ek = [str(x) for x in (_json(ham).get("aramalar") or [])][:3]
            except (ValueError, TypeError, AttributeError):
                ek = []
        parcalar, kenarlar = self.ara(soru, derinlik, ek)
        adlar = [self.graf.varliklar[v].ad for v in self.graf.bagla(soru)]
        if not parcalar:
            s = Sonuc(KANIT_YOK, [], (time.perf_counter() - t0) * 1000, 0, adlar)
            s.tokens_in, s.tokens_out = sayac
            return s
        cevap, dayanak, cumleler, baglam = self._sor_model(soru, parcalar, kenarlar, sayac)
        if self.ayar.tekrar_dene and cevap == KANIT_YOK:
            genis, kenarlar = self.ara(soru, 3, ek, k=self.ayar.k + 4, butce=int(self.ayar.butce * 1.6))
            eski = {(p.sid, p.no) for p in parcalar}
            yeni = [p for p in genis if (p.sid, p.no) not in eski]
            if yeni:
                parcalar = yeni
                cevap, dayanak, cumleler, baglam = self._sor_model(soru, parcalar, kenarlar, sayac)
        atiflar, atilan = [], 0
        if cevap != KANIT_YOK:
            for n in dayanak:
                if 1 <= n <= len(cumleler):
                    atiflar.append(self._atif(*cumleler[n - 1]))
                else:
                    atilan += 1  # var olmayan cümle numarası: atıf üretilmez
            if not atiflar:
                atiflar = [self._atif(sid, c, otomatik=True) for sid, c in destek_bul(cevap, cumleler)]
        uyarilar = []
        if cevap != KANIT_YOK:
            for u in celiski.celiskiler(soru, cevap, cumleler):
                u["ornekler"] = [self._atif(o["source_id"], o["quote"]) for o in u["ornekler"]]
                uyarilar.append(u)
            uyarilar += celiski.guvenilirlik_uyarisi(atiflar)
            eksik = celiski.dogrulanamayan_sayilar(cevap, f"{baglam}\n{soru}")
            if eksik:
                uyarilar.append({"tur": "dogrulanamayan", "mesaj": "Cevaptaki şu sayılar kaynak cümlelerde "
                                                                  f"geçmiyor: {', '.join(eksik)}"})
        if self.ayar.yogun and self.gomme_hatasi:
            uyarilar.append({"tur": "kismi_calisma", "mesaj": "Gömme modeline ulaşılamadı; arama yalnızca sözcük "
                                                             "ve graf ile yapıldı."})
        s = Sonuc(cevap, atiflar, (time.perf_counter() - t0) * 1000, len(parcalar), adlar, atilan,
                  kaynaklar=list(dict.fromkeys(p.sid for p in parcalar)))
        s.tokens_in, s.tokens_out = sayac
        s.uyarilar = uyarilar
        return s


def cevap_ayikla(ham: str) -> tuple[str, list[int]]:
    """Model çıktısından cevap metni ve cümle numaraları. Bozuk çıktı "Kanıt yok" sayılır."""
    try:
        j = _json(ham)
        cevap, dayanak = j.get("cevap"), j.get("dayanak")
    except (ValueError, TypeError, AttributeError):
        return KANIT_YOK, []
    if isinstance(cevap, list):
        cevap = "; ".join(str(x) for x in cevap)
    elif isinstance(cevap, dict):
        cevap = "; ".join(str(x) for x in cevap.values())
    elif isinstance(cevap, (int, float)) and not isinstance(cevap, bool):
        cevap = str(cevap)
    if not isinstance(cevap, str) or not cevap.strip():
        return KANIT_YOK, []
    cevap = cevap.strip()
    if kucult(cevap).rstrip(". ") in ("kanit yok", "bilgi yok"):
        return KANIT_YOK, []
    numaralar = []
    for x in dayanak if isinstance(dayanak, list) else [dayanak]:
        numaralar += [int(n) for n in re.findall(r"\d+", str(x))] if x is not None else []
    return cevap, list(dict.fromkeys(numaralar))[:6]


def destek_bul(cevap: str, cumleler: list[tuple[str, str]], maks: int = 2) -> list[tuple[str, str]]:
    """Model numara vermediyse: cevabın her parçasını aynen (sözcük sırasıyla) içeren cümleler."""
    cikti = []
    for parca in cevap.split(";"):
        p = " ".join(re.findall(r"\w+", kucult(parca.replace("Evet:", ""))))
        if len(p) < 3:
            continue
        for sid, c in cumleler:
            if f" {p} " in f" {' '.join(re.findall(r'[a-z0-9]+', kucult(c)))} " and (sid, c) not in cikti:
                cikti.append((sid, c))
                break
    return cikti[:maks]
