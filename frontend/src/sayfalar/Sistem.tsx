import { api } from "../api";
import { Hata, Yukleniyor, sn } from "../bilesenler/ortak";
import type { Bilesen } from "../tipler";
import { useYukle } from "../yukle";

const kisa = (n: number) => n.toLocaleString("tr-TR");

const SEBEP: Record<string, string> = {
  model_servisi_yok: "Ollama'ya ulaşılamıyor",
  model_zaman_asimi: "Ollama zamanında cevap vermedi",
  graf_veritabani_yok: "Neo4j'ye ulaşılamıyor",
  ajan_yok: "Ajan servisine ulaşılamıyor",
  ajan_zaman_asimi: "Ajan servisi zamanında cevap vermedi",
};

/** Bir bileşenin durumunu tek satırda söyler: çalışıyor mu, değilse sebebi ve ne yapılacağı. */
function durumMetni(b: Bilesen | undefined, ad: string): { metin: string; iyi: boolean } {
  if (!b) return { metin: "Bilgi yok", iyi: false };
  if (b.durum === "ok") return { metin: ad === "Model" && b.model ? `Çalışıyor (${b.model} yüklü)` : "Çalışıyor", iyi: true };
  if (b.durum === "model_yok") return { metin: `Ollama açık ama ${b.model ?? "model"} yüklü değil. "ollama pull" ile indir.`, iyi: false };
  return { metin: (b.kod && SEBEP[b.kod]) || b.mesaj || "Çalışmıyor", iyi: false };
}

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

      {veri.bilesenler && (
        <section className="kart">
          <h3>Bileşenler</h3>
          <table>
            <tbody>
              {veri.bilesenler.ajan ? (
                <tr>
                  <td>Ajan servisi</td>
                  <td className="kotu">{durumMetni(veri.bilesenler.ajan, "Ajan").metin}</td>
                </tr>
              ) : (
                <>
                  <tr>
                    <td>Model servisi (Ollama)</td>
                    <td className={durumMetni(veri.bilesenler.model, "Model").iyi ? "iyi" : "kotu"}>
                      {durumMetni(veri.bilesenler.model, "Model").metin}
                    </td>
                  </tr>
                  <tr>
                    <td>Graf veritabanı (Neo4j)</td>
                    <td className={durumMetni(veri.bilesenler.graf, "Graf").iyi ? "iyi" : "kotu"}>
                      {durumMetni(veri.bilesenler.graf, "Graf").metin}
                    </td>
                  </tr>
                  {veri.bilesenler.sayfa_sayisi !== undefined && (
                    <tr>
                      <td>Kaynak sayfa metni</td>
                      <td className={veri.bilesenler.sayfa_sayisi > 0 ? "iyi" : "kotu"}>
                        {veri.bilesenler.sayfa_sayisi > 0
                          ? `${veri.bilesenler.sayfa_sayisi} sayfa`
                          : "Yok. python -m src.toplama.indir ile indir."}
                      </td>
                    </tr>
                  )}
                  {veri.bilesenler.motor === "klasik" ? (
                    <>
                      <tr>
                        <td>Hibrit erişim (graf + vektör)</td>
                        <td>{veri.bilesenler.hibrit ? "Açık" : "Kapalı (GRAPHRAG_HIBRIT=1 ile açılır)"}</td>
                      </tr>
                      <tr>
                        <td>Pasaj sıralama</td>
                        <td>{veri.bilesenler.gomme ? "Gömme benzerliği" : "Anahtar sözcük (GRAPHRAG_PASAJ=gomme ile gömme)"}</td>
                      </tr>
                    </>
                  ) : (
                    <tr>
                      <td>Arama motoru</td>
                      <td>Hibrit: sözcük (BM25) + anlam (gömme) + graf</td>
                    </tr>
                  )}
                </>
              )}
            </tbody>
          </table>
        </section>
      )}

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
                    <td className={o.karsilandi ? "iyi" : o.karsilandi === null ? "bekliyor" : "kotu"}>
                      {o.karsilandi === null ? "Ölçülmedi" : o.karsilandi ? "Karşılandı" : "Karşılanmadı"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="iz" style={{ marginTop: 12 }}>
              {h.soru_sayisi} soruluk test setinden. Kaynak: {h.kaynak ?? "results/ klasöründeki son ölçüm"}.
            </p>
          </>
        ) : (
          <p className="bekliyor">Ölçüm bekliyor. Servisler açıkken python -m src.olcum.otomatik komutunu çalıştır.</p>
        )}
      </section>
    </>
  );
}
