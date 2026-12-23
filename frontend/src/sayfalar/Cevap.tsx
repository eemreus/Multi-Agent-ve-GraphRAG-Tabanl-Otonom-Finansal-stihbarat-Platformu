import { useEffect, useState } from "react";

import { ApiHatasi, api } from "../api";
import { Hata, KaynakChip, Muhur, SilOnayi, Yukleniyor, sn } from "../bilesenler/ortak";
import type { Arastirma } from "../tipler";
import { git } from "../yonlendirme";
import { useYukle } from "../yukle";

const UYARI_BASLIGI: Record<string, string> = {
  celiski: "Olası kaynak çelişkisi",
  dusuk_guvenilirlik: "Düşük güvenilirlikli kaynak",
  dogrulanamayan: "Doğrulanamayan sayı",
  kismi_calisma: "Sistem kısmi çalışıyor",
};

export function Cevap({ id }: { id: string }) {
  const { veri, hata, yukleniyor, tekrar } = useYukle(() => api.getir(id), [id]);
  const [kayit, setKayit] = useState<Arastirma | null>(null);
  const [notMetni, setNotMetni] = useState("");
  const [baslikDuzen, setBaslikDuzen] = useState<string | null>(null);
  const [silOnay, setSilOnay] = useState(false);
  const [bekliyor, setBekliyor] = useState(false);
  const [mesaj, setMesaj] = useState<{ tur: "ok" | "hata"; metin: string } | null>(null);

  useEffect(() => {
    if (veri) {
      setKayit(veri);
      setNotMetni(veri.not);
    }
  }, [veri]);

  async function guncelle(alanlar: { baslik?: string; not?: string }, basari: string) {
    setBekliyor(true);
    setMesaj(null);
    try {
      const g = await api.guncelle(id, alanlar);
      setKayit(g);
      setNotMetni(g.not);
      setMesaj({ tur: "ok", metin: basari });
      return true;
    } catch (e) {
      setMesaj({ tur: "hata", metin: e instanceof ApiHatasi ? e.message : "Kaydedilemedi." });
      return false;
    } finally {
      setBekliyor(false);
    }
  }

  async function sil() {
    setBekliyor(true);
    try {
      await api.sil(id);
      git("arastirmalar");
    } catch (e) {
      setSilOnay(false);
      setMesaj({ tur: "hata", metin: e instanceof ApiHatasi ? e.message : "Silinemedi." });
      setBekliyor(false);
    }
  }

  if (yukleniyor && !kayit) return <Yukleniyor baslik="Araştırma açılıyor…" />;
  if (hata && !kayit) return <Hata metin={hata} tekrar={tekrar} />;
  if (!kayit) return null;

  const y = kayit.yanit;
  const vektor = y.yontem === "vektor";
  const notDegisti = notMetni !== kayit.not;
  const bilgi = new Map((y.kaynak_bilgileri ?? []).map((k) => [k.source_id, k]));

  return (
    <>
      <div className="bas">
        <div style={{ maxWidth: 800 }}>
          <div className="iz">
            <a href="#/arastirmalar" style={{ color: "inherit" }}>
              Araştırmalarım
            </a>{" "}
            / Cevap
          </div>
          {baslikDuzen === null ? (
            <h1 className="kucuk" style={{ marginTop: 8 }}>
              {kayit.baslik}
            </h1>
          ) : (
            <form
              style={{ display: "flex", gap: 8, marginTop: 8 }}
              onSubmit={(e) => {
                e.preventDefault();
                void guncelle({ baslik: baslikDuzen }, "Ad kaydedildi.").then((ok) => ok && setBaslikDuzen(null));
              }}
            >
              <input className="girdi" aria-label="Yeni ad" value={baslikDuzen} maxLength={200} autoFocus onChange={(e) => setBaslikDuzen(e.target.value)} />
              <button className="btn" type="submit" disabled={bekliyor}>
                Kaydet
              </button>
              <button className="btn2" type="button" onClick={() => setBaslikDuzen(null)}>
                Vazgeç
              </button>
            </form>
          )}
          {kayit.baslik !== kayit.soru && <p className="alt">Soru: {kayit.soru}</p>}
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button className="btn2" onClick={() => setBaslikDuzen(kayit.baslik)}>
            Adı değiştir
          </button>
          <button className="btn3" onClick={() => setSilOnay(true)}>
            Sil
          </button>
        </div>
      </div>

      <div className="iki-sutun">
        <div className="sol">
          <div className="kart cevap-kart">
            <Muhur guven={y.guven} atif={y.atiflar.length} buyuk />
            <div style={{ minWidth: 0 }}>
              <div className="iz">Cevap</div>
              <div className="cevap-metin">{y.cevap}</div>
              <div className="rozetler">
                <span className="rozet">{sn(y.gecikme_ms)}</span>
                <span className="rozet">{vektor ? "GraphRAG değil, vektör RAG" : `derinlik ${y.derinlik}`}</span>
                <span className="rozet">{y.kanit_sayisi} kanıt sayfası</span>
                {!vektor && <span className="rozet">{y.atilan_atif} atıf elendi</span>}
                <span className="rozet">{y.onbellek ? "önbellekten geldi" : "önbellekten değil"}</span>
                {y.token_sayisi > 0 && <span className="rozet">{y.token_sayisi.toLocaleString("tr-TR")} token</span>}
              </div>
            </div>
          </div>

          {(y.uyarilar ?? []).map((u, n) => (
            <div className="kart uyari" role="alert" key={`${u.tur}-${n}`}>
              <h3>{UYARI_BASLIGI[u.tur] ?? "Uyarı"}</h3>
              <p className="alt" style={{ marginTop: 0 }}>
                {u.mesaj}
              </p>
              {(u.ornekler ?? []).map((a, i) => (
                <div className="atif" key={`${a.source_id}-${i}`}>
                  “{a.quote}”
                  <div>
                    <KaynakChip kimlik={a.source_id} kaynak={a} />
                  </div>
                </div>
              ))}
            </div>
          ))}

          <div className="kart">
            <h3>{vektor ? "Bakılan kaynaklar" : "Atıflar"}</h3>
            {vektor ? (
              <>
                <p className="iz" style={{ marginBottom: 10 }}>
                  Vektör RAG atıf üretmez; cevabı yazarken bakılan kaynak sayfalar:
                </p>
                <div className="rozetler" style={{ marginTop: 0 }}>
                  {y.kaynaklar.map((k, i) => (
                    <KaynakChip key={k} no={i + 1} kimlik={k} kaynak={bilgi.get(k)} />
                  ))}
                </div>
              </>
            ) : y.atiflar.length === 0 ? (
              <p className="alt" style={{ marginTop: 0 }}>
                {y.guven === "kanit_yok"
                  ? "Kaynak sayfalarda bu soruyu yanıtlayan bilgi bulunamadı."
                  : "Cevaptaki alıntılar kaynak sayfada bulunamadığı için elendi. Cevaba temkinli yaklaş."}
              </p>
            ) : (
              y.atiflar.map((a, i) => (
                <div className="atif" key={`${a.source_id}-${i}`}>
                  “{a.quote}”
                  <div>
                    <KaynakChip no={i + 1} kimlik={a.source_id} kaynak={a} />
                    {a.otomatik && <span className="iz"> cevabı içeren cümle otomatik eşleştirildi</span>}
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="kart">
            <h3>Notum</h3>
            <textarea
              className="girdi"
              rows={3}
              aria-label="Notum"
              placeholder="Bu araştırma için bir not yaz…"
              value={notMetni}
              maxLength={2000}
              onChange={(e) => setNotMetni(e.target.value)}
            />
            <div style={{ display: "flex", gap: 12, alignItems: "center", marginTop: 12 }}>
              <button className="btn2" disabled={!notDegisti || bekliyor} onClick={() => void guncelle({ not: notMetni }, "Not kaydedildi.")}>
                Notu kaydet
              </button>
              {mesaj && (
                <span className={mesaj.tur === "hata" ? "hata-metin" : "iz"} style={{ margin: 0 }} role={mesaj.tur === "hata" ? "alert" : "status"}>
                  {mesaj.metin}
                </span>
              )}
            </div>
          </div>
        </div>

        <aside className="sag kart">
          <h3>Güven mührü nasıl hesaplanır?</h3>
          <div className="aciklama">
            <div><span className="nokta" style={{ background: "var(--yesil)" }} />Yüksek: en az 1 atıf doğrulandı, hiçbiri elenmedi</div>
            <div><span className="nokta" style={{ background: "var(--sari)" }} />Orta: atıf doğrulandı; bazıları elendi, kaynaklar çelişiyor ya da güvenilirlik düşük</div>
            <div><span className="nokta" style={{ background: "var(--kirmizi)" }} />Düşük: doğrulanmış atıf yok ya da cevapta kaynakta geçmeyen sayı var</div>
            <div><span className="nokta" style={{ background: "var(--gri)" }} />Kanıt yok: sistem "Kanıt yok" dedi</div>
            <div><span className="nokta" style={{ background: "var(--gri)" }} />Atıfsız: vektör RAG atıf üretmez</div>
          </div>
        </aside>
      </div>

      {silOnay && <SilOnayi soru={kayit.baslik} bekliyor={bekliyor} onayla={() => void sil()} vazgec={() => setSilOnay(false)} />}
    </>
  );
}
