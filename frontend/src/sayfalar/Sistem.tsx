import { api } from "../api";
import { Hata, Yukleniyor, sn } from "../bilesenler/ortak";
import { useYukle } from "../yukle";

const kisa = (n: number) => n.toLocaleString("tr-TR");

export function Sistem() {
  const { veri, hata, yukleniyor, tekrar } = useYukle(() => api.sistem(), []);
  if (yukleniyor && !veri) return <Yukleniyor baslik="Sistem durumu okunuyor…" />;
  if (hata) return <Hata metin={hata} tekrar={tekrar} />;
  if (!veri) return null;
  const t = veri.telemetri;
  const h = veri.hedefler;

  return (
    <>
      <div className="bas">
        <div>
          <h1>Sistem ve ölçüm</h1>
          <p className="alt">Gateway durumu, kullanım ölçümü ve proje hedefleri.</p>
        </div>
        <button className="btn2" onClick={tekrar}>
          Yenile
        </button>
      </div>

      {t ? (
        <div className="kutular">
          <div className="kart kutu">
            <span className="iz">Model isteği</span>
            <div className="deger">{kisa(t.model_istegi)}</div>
          </div>
          <div className="kart kutu">
            <span className="iz">Önbellek isabeti</span>
            <div className="deger">{kisa(t.onbellek_isabeti)}</div>
          </div>
          <div className="kart kutu">
            <span className="iz">Süre p50 / p95</span>
            <div className="deger">
              {sn(t.p50_ms)} / {sn(t.p95_ms)}
            </div>
          </div>
          <div className="kart kutu">
            <span className="iz">Token (girdi / çıktı)</span>
            <div className="deger">
              {kisa(t.toplam_girdi_token)} / {kisa(t.toplam_cikti_token)}
            </div>
          </div>
        </div>
      ) : (
        <section className="kart">
          <p className="bekliyor">Telemetri kapalı. Ölçüm tutmak için gateway'i PostgreSQL ile (docker compose) çalıştır.</p>
        </section>
      )}

      <section className="kart">
        <h3>Proje hedefleri</h3>
        {h ? (
          <>
            <table>
              <thead>
                <tr>
                  <th>Ölçüt</th>
                  <th>Ölçülen</th>
                  <th>Hedef</th>
                  <th>Durum</th>
                </tr>
              </thead>
              <tbody>
                {h.olcutler.map((o) => (
                  <tr key={o.ad}>
                    <td>{o.ad}</td>
                    <td>{o.olculen}</td>
                    <td>{o.hedef}</td>
                    <td className={o.karsilandi ? "iyi" : "kotu"}>{o.karsilandi ? "Karşılandı" : "Karşılanmadı"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="iz" style={{ marginTop: 12 }}>
              {h.soru_sayisi} soruluk test setinden, results/ klasöründeki son ölçüm dosyalarına göre.
            </p>
          </>
        ) : (
          <p className="bekliyor">Ölçüm bekliyor. results/ klasöründe GraphRAG ve vektör sonuç dosyaları yok.</p>
        )}
      </section>
    </>
  );
}
