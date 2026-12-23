import { type FormEvent, useState } from "react";

import { ApiHatasi, anahtarKaydet, api } from "../api";
import { git } from "../yonlendirme";

export function Giris({ girildi }: { girildi: () => void }) {
  const [anahtar, setAnahtar] = useState("");
  const [goster, setGoster] = useState(false);
  const [hata, setHata] = useState<string | null>(null);
  const [bekliyor, setBekliyor] = useState(false);

  async function gonder(e: FormEvent) {
    e.preventDefault();
    const a = anahtar.trim();
    if (!a) {
      setHata("API anahtarını yaz.");
      return;
    }
    setBekliyor(true);
    setHata(null);
    try {
      await api.giris(a);
      anahtarKaydet(a);
      girildi();
      git("arastirmalar");
    } catch (e2) {
      setHata(e2 instanceof ApiHatasi && e2.durum === 401 ? "Anahtar geçersiz. Anahtarı kontrol edip tekrar dene." : e2 instanceof ApiHatasi ? e2.message : "Beklenmeyen hata.");
    } finally {
      setBekliyor(false);
    }
  }

  return (
    <div className="giris">
      <section className="sol">
        <div className="logo" style={{ margin: 0 }}>
          <i />
          ParaGöz
        </div>
        <h1>Her cevabın bir kaynağı var.</h1>
        <p>
          Sorunu yaz. ParaGöz, KAP bildirimlerini ve haber sayfalarını bilgi grafiğinde tarar; cevabı kaynaktan
          alıntıyla gösterir.
        </p>
        <div className="kart satir-ic">
          <div className="muhur yuksek" aria-hidden="true">
            <b>Atıf</b>
            <span>kontrol</span>
          </div>
          <div style={{ color: "#cfdbe8", lineHeight: 1.5 }}>
            Her alıntı kaynak sayfanın metninden aynen alınır; kaynakta bulunamayan alıntı cevaba konmaz. Güncel
            ölçümler Sistem sayfasında.
          </div>
        </div>
      </section>
      <section className="sag">
        <h1 style={{ fontSize: 26 }}>Giriş yap</h1>
        <p className="alt">Ekibinden aldığın API anahtarıyla gir.</p>
        <form onSubmit={gonder}>
          <label className="etiket" htmlFor="anahtar" style={{ marginTop: 24 }}>
            API anahtarı
          </label>
          <input
            id="anahtar"
            className="girdi"
            type={goster ? "text" : "password"}
            value={anahtar}
            onChange={(e) => setAnahtar(e.target.value)}
            autoComplete="off"
            autoFocus
            aria-describedby="anahtar-not"
          />
          <p id="anahtar-not" className="iz">
            Anahtar yalnızca bu tarayıcı oturumunda tutulur, sekmeyi kapatınca silinir.
          </p>
          <label className="iz" style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input type="checkbox" checked={goster} onChange={(e) => setGoster(e.target.checked)} /> Anahtarı göster
          </label>
          <button className="btn" type="submit" disabled={bekliyor} style={{ marginTop: 18 }}>
            {bekliyor ? "Kontrol ediliyor…" : "Giriş yap"}
          </button>
          {hata && (
            <p className="hata-metin" role="alert">
              {hata}
            </p>
          )}
        </form>
      </section>
    </div>
  );
}
