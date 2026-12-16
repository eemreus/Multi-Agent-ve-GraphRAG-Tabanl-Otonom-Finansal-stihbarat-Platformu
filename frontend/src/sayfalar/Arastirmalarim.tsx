import { useEffect, useState } from "react";

import { ApiHatasi, api } from "../api";
import { Bos, Hata, Muhur, SilOnayi, Yukleniyor, sn, tarihYaz } from "../bilesenler/ortak";
import type { ArastirmaOzet } from "../tipler";
import { git } from "../yonlendirme";
import { useYukle } from "../yukle";

const YONTEM = { graphrag: "GraphRAG", vektor: "Vektör RAG" } as const;

export function Arastirmalarim() {
  const [ara, setAra] = useState("");
  const [aranan, setAranan] = useState("");
  const [silinecek, setSilinecek] = useState<ArastirmaOzet | null>(null);
  const [silBekliyor, setSilBekliyor] = useState(false);
  const [duzenlenen, setDuzenlenen] = useState<{ id: string; baslik: string } | null>(null);
  const [eylemHatasi, setEylemHatasi] = useState<string | null>(null);

  // Her tuş vuruşunda sunucuya gitmemek için yazma durunca 300 ms sonra aranır.
  useEffect(() => {
    const t = setTimeout(() => setAranan(ara.trim()), 300);
    return () => clearTimeout(t);
  }, [ara]);

  const { veri, hata, yukleniyor, tekrar } = useYukle(() => api.listele(aranan), [aranan]);

  async function sil() {
    if (!silinecek) return;
    setSilBekliyor(true);
    try {
      await api.sil(silinecek.id);
      setSilinecek(null);
      tekrar();
    } catch (e) {
      setSilinecek(null);
      setEylemHatasi(e instanceof ApiHatasi ? e.message : "Silinemedi.");
    } finally {
      setSilBekliyor(false);
    }
  }

  async function adiKaydet() {
    if (!duzenlenen) return;
    try {
      await api.guncelle(duzenlenen.id, { baslik: duzenlenen.baslik });
      setDuzenlenen(null);
      tekrar();
    } catch (e) {
      setEylemHatasi(e instanceof ApiHatasi ? e.message : "Kaydedilemedi.");
    }
  }

  return (
    <>
      <div className="bas">
        <div>
          <h1>Araştırmalarım</h1>
          <p className="alt">Sorduğun sorular, cevaplar ve notların burada saklanır.</p>
        </div>
        <button className="btn" onClick={() => git("yeni")}>
          Yeni soru sor
        </button>
      </div>
      <input
        className="girdi"
        style={{ maxWidth: 420 }}
        type="search"
        placeholder="Araştırmalarda ara…"
        aria-label="Araştırmalarda ara"
        value={ara}
        onChange={(e) => setAra(e.target.value)}
      />
      {eylemHatasi && <Hata metin={eylemHatasi} tekrar={() => setEylemHatasi(null)} />}
      {yukleniyor && !veri && <Yukleniyor />}
      {hata && <Hata metin={hata} tekrar={tekrar} />}
      {veri && veri.length === 0 && !hata &&
        (aranan ? (
          <Bos baslik="Eşleşen araştırma yok" metin={`“${aranan}” için sonuç bulunamadı. Başka bir sözcük dene.`} />
        ) : (
          <Bos
            baslik="Henüz araştırma yok"
            metin="İlk sorunu sor, cevap ve atıflar burada saklansın."
            eylem={
              <button className="btn" onClick={() => git("yeni")}>
                Yeni soru sor
              </button>
            }
          />
        ))}
      {veri && veri.length > 0 && (
        <div className="kart liste">
          {veri.map((a) => (
            <div className="satir" key={a.id}>
              <Muhur guven={a.guven} atif={a.atif_sayisi} />
              <div className="metin">
                {duzenlenen?.id === a.id ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void adiKaydet();
                    }}
                    style={{ display: "flex", gap: 8 }}
                  >
                    <input
                      className="girdi"
                      aria-label="Yeni ad"
                      value={duzenlenen.baslik}
                      maxLength={200}
                      autoFocus
                      onChange={(e) => setDuzenlenen({ id: a.id, baslik: e.target.value })}
                    />
                    <button className="btn" type="submit" style={{ padding: "8px 14px" }}>
                      Kaydet
                    </button>
                    <button className="btn2" type="button" onClick={() => setDuzenlenen(null)} style={{ padding: "8px 14px" }}>
                      Vazgeç
                    </button>
                  </form>
                ) : (
                  <div className="baslik">{a.baslik}</div>
                )}
                <div className="iz" style={{ marginTop: 6 }}>
                  {[
                    tarihYaz(a.tarih),
                    YONTEM[a.yontem],
                    a.yontem === "graphrag" && a.derinlik ? `derinlik ${a.derinlik}` : "",
                    a.kanit_sayisi ? `${a.kanit_sayisi} kanıt sayfası` : "",
                    a.gecikme_ms != null ? sn(a.gecikme_ms) : "",
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </div>
              </div>
              {a.not_var && <span className="rozet">Not var</span>}
              <div className="eylemler">
                <button className="btn2" onClick={() => git(`arastirma/${a.id}`)}>
                  Aç
                </button>
                <button className="btn2" onClick={() => setDuzenlenen({ id: a.id, baslik: a.baslik })}>
                  Adı değiştir
                </button>
                <button className="btn3" onClick={() => setSilinecek(a)}>
                  Sil
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      {silinecek && (
        <SilOnayi soru={silinecek.baslik} bekliyor={silBekliyor} onayla={() => void sil()} vazgec={() => setSilinecek(null)} />
      )}
    </>
  );
}
